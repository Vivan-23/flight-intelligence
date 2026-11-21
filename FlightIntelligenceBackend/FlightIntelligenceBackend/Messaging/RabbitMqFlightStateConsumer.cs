using System.Text;
using System.Text.Json;
using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Models;
using FlightIntelligenceBackend.Realtime;
using Microsoft.EntityFrameworkCore;
using RabbitMQ.Client;
using RabbitMQ.Client.Events;

namespace FlightIntelligenceBackend.Messaging;

/// <summary>
/// Persists RabbitMQ flight-state events with at-least-once delivery. A message
/// is acknowledged only after its database transaction has committed.
/// </summary>
public sealed class RabbitMqFlightStateConsumer : BackgroundService
{
    public const string Exchange = "flight.events";
    public const string Queue = "flight.state.persist";
    public const string RoutingKey = "flight.state.updated";
    public const string DeadLetterExchange = "flight.events.dlx";
    public const string DeadLetterQueue = "flight.state.dead";

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
    };

    private readonly IServiceScopeFactory _scopeFactory;
    private readonly ConnectionFactory _factory;
    private readonly ILogger<RabbitMqFlightStateConsumer> _logger;
    private readonly IFlightStateRealtimePublisher _realtimePublisher;
    private IConnection? _connection;
    private IModel? _channel;

    public RabbitMqFlightStateConsumer(
        IServiceScopeFactory scopeFactory,
        ConnectionFactory factory,
        IFlightStateRealtimePublisher realtimePublisher,
        ILogger<RabbitMqFlightStateConsumer> logger)
    {
        _scopeFactory = scopeFactory;
        _factory = factory;
        _realtimePublisher = realtimePublisher;
        _logger = logger;
    }

    // Deliveries waiting to be persisted. Prefetch bounds how many are in flight.
    private const ushort PrefetchCount = 500;
    private const int MaxBatchSize = 500;
    private static readonly TimeSpan BatchWindow = TimeSpan.FromMilliseconds(50);
    private readonly object _channelLock = new();
    private System.Threading.Channels.Channel<Delivery>? _pending;

    private sealed record Delivery(ulong Tag, string? MessageId, byte[] Body);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                _pending = System.Threading.Channels.Channel.CreateUnbounded<Delivery>(
                    new System.Threading.Channels.UnboundedChannelOptions { SingleReader = true });
                ConnectAndConsume();
                _logger.LogInformation("RabbitMQ consumer is listening on {Queue} (batches of up to {Batch})", Queue, MaxBatchSize);
                await ProcessBatchesAsync(_pending.Reader, stoppingToken);
            }
            catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
            {
                break;
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "RabbitMQ consumer connection failed; retrying in 5 seconds");
                await Task.Delay(TimeSpan.FromSeconds(5), stoppingToken);
            }
            finally
            {
                // Unacknowledged deliveries return to the queue when the channel closes.
                DisposeConnection();
            }
        }
    }

    private void ConnectAndConsume()
    {
        _connection = _factory.CreateConnection();
        _channel = _connection.CreateModel();
        DeclareTopology(_channel);
        _channel.BasicQos(prefetchSize: 0, prefetchCount: PrefetchCount, global: false);
        var pending = _pending!;
        _channel.ModelShutdown += (_, _) => pending.Writer.TryComplete();

        var consumer = new EventingBasicConsumer(_channel);
        // The callback only queues the delivery; all channel calls happen on the
        // batch loop under _channelLock (IModel is not thread-safe).
        consumer.Received += (_, delivery) => pending.Writer.TryWrite(
            new Delivery(delivery.DeliveryTag, delivery.BasicProperties?.MessageId, delivery.Body.ToArray()));
        lock (_channelLock)
        {
            _channel.BasicConsume(queue: Queue, autoAck: false, consumer: consumer);
        }
    }

    private async Task ProcessBatchesAsync(System.Threading.Channels.ChannelReader<Delivery> reader, CancellationToken ct)
    {
        var batch = new List<Delivery>(MaxBatchSize);
        while (await reader.WaitToReadAsync(ct))
        {
            batch.Clear();
            var deadline = DateTime.UtcNow + BatchWindow;
            while (batch.Count < MaxBatchSize)
            {
                if (reader.TryRead(out var item))
                {
                    batch.Add(item);
                    continue;
                }
                var remaining = deadline - DateTime.UtcNow;
                if (remaining <= TimeSpan.Zero) break;
                using var wait = CancellationTokenSource.CreateLinkedTokenSource(ct);
                wait.CancelAfter(remaining);
                try
                {
                    if (!await reader.WaitToReadAsync(wait.Token)) break;
                }
                catch (OperationCanceledException) when (!ct.IsCancellationRequested)
                {
                    break;
                }
            }
            if (batch.Count > 0)
            {
                await HandleBatchAsync(batch, ct);
            }
        }
        throw new InvalidOperationException("RabbitMQ channel closed");
    }

    private async Task HandleBatchAsync(List<Delivery> batch, CancellationToken ct)
    {
        var valid = new List<(Delivery Delivery, FlightStateQueueEvent Message)>(batch.Count);
        foreach (var delivery in batch)
        {
            try
            {
                valid.Add((delivery, Parse(delivery.Body)));
            }
            catch (PermanentMessageException ex)
            {
                _logger.LogWarning(ex, "Rejecting invalid RabbitMQ message {MessageId} to dead-letter queue", delivery.MessageId);
                Reject(delivery);
            }
        }
        if (valid.Count == 0) return;

        List<FlightState> committed;
        List<Delivery> rejected;
        try
        {
            (committed, rejected) = await PersistBatchAsync(valid, ct);
        }
        catch (Exception ex) when (!ct.IsCancellationRequested)
        {
            _logger.LogError(ex, "Database persistence failed for a batch of {Count} messages; they will be retried", valid.Count);
            lock (_channelLock)
            {
                foreach (var (delivery, _) in valid)
                    _channel?.BasicNack(delivery.Tag, multiple: false, requeue: true);
            }
            return;
        }

        var rejectedTags = rejected.Select(d => d.Tag).ToHashSet();
        foreach (var delivery in rejected) Reject(delivery);
        lock (_channelLock)
        {
            foreach (var (delivery, _) in valid)
                if (!rejectedTags.Contains(delivery.Tag))
                    _channel?.BasicAck(delivery.Tag, multiple: false);
        }

        foreach (var state in committed)
        {
            try
            {
                await _realtimePublisher.PublishCommittedAsync(state, ct);
            }
            catch (Exception ex) when (!ct.IsCancellationRequested)
            {
                // The commit already succeeded; clients resync from REST on reconnect.
                _logger.LogError(ex, "Could not broadcast committed state for {FlightId}; clients must resync", state.FlightId);
            }
        }
    }

    private void Reject(Delivery delivery)
    {
        lock (_channelLock)
        {
            _channel?.BasicReject(delivery.Tag, requeue: false);
        }
    }

    private static FlightStateQueueEvent Parse(byte[] body)
    {
        FlightStateQueueEvent? message;
        try
        {
            message = JsonSerializer.Deserialize<FlightStateQueueEvent>(body, JsonOptions);
        }
        catch (JsonException ex)
        {
            throw new PermanentMessageException("Message body is not valid JSON.", ex);
        }
        Validate(message);
        return message!;
    }

    /// <summary>
    /// Persist a batch in one transaction: history points, latest states and
    /// inbox rows. Returns the latest states to broadcast and the deliveries
    /// to reject (unknown flights).
    /// </summary>
    private async Task<(List<FlightState> Committed, List<Delivery> Rejected)> PersistBatchAsync(
        List<(Delivery Delivery, FlightStateQueueEvent Message)> items, CancellationToken ct)
    {
        await using var scope = _scopeFactory.CreateAsyncScope();
        var db = scope.ServiceProvider.GetRequiredService<FlightIntelligenceDbContext>();

        var eventIds = items.Select(i => i.Message.EventId).Distinct().ToList();
        var seen = (await db.QueueInboxMessages
            .Where(m => eventIds.Contains(m.EventId))
            .Select(m => m.EventId)
            .ToListAsync(ct)).ToHashSet();

        var fresh = new List<(Delivery Delivery, FlightStateQueueEvent Message)>();
        foreach (var item in items)
        {
            // Duplicates (already persisted or repeated within the batch) are only acknowledged.
            if (seen.Add(item.Message.EventId)) fresh.Add(item);
        }
        if (fresh.Count == 0) return (new List<FlightState>(), new List<Delivery>());

        var flightIds = fresh.Select(i => i.Message.Data!.FlightId).Distinct().ToList();
        var existingFlights = (await db.Flights
            .Where(f => flightIds.Contains(f.FlightId))
            .Select(f => f.FlightId)
            .ToListAsync(ct)).ToHashSet();

        var rejected = fresh.Where(i => !existingFlights.Contains(i.Message.Data!.FlightId))
            .Select(i => i.Delivery).ToList();
        foreach (var r in rejected)
            _logger.LogWarning("Rejecting message {MessageId}: flight does not exist", r.MessageId);
        var accepted = fresh.Where(i => existingFlights.Contains(i.Message.Data!.FlightId)).ToList();
        if (accepted.Count == 0) return (new List<FlightState>(), rejected);

        var acceptedFlights = accepted.Select(i => i.Message.Data!.FlightId).Distinct().ToList();
        var states = await db.FlightStates
            .Where(s => acceptedFlights.Contains(s.FlightId))
            .ToDictionaryAsync(s => s.FlightId, ct);

        var timestamps = accepted.Select(i => i.Message.Data!.TimestampUtc).Distinct().ToList();
        var existingPoints = (await db.FlightTrajectoryPoints
            .Where(p => acceptedFlights.Contains(p.FlightId) && timestamps.Contains(p.TimestampUtc))
            .Select(p => new { p.FlightId, p.TimestampUtc })
            .ToListAsync(ct))
            .Select(p => (p.FlightId, p.TimestampUtc.UtcTicks))
            .ToHashSet();

        var changed = new Dictionary<string, FlightState>();
        var now = DateTimeOffset.UtcNow;
        foreach (var (_, message) in accepted.OrderBy(i => i.Message.Data!.TimestampUtc))
        {
            var payload = message.Data!;
            if (!states.TryGetValue(payload.FlightId, out var state))
            {
                state = ToEntity(payload);
                db.FlightStates.Add(state);
                states[payload.FlightId] = state;
                changed[payload.FlightId] = state;
            }
            else if (payload.TimestampUtc >= state.TimestampUtc)
            {
                Apply(state, payload);
                changed[payload.FlightId] = state;
            }

            // Every observed point is kept, including late deliveries.
            if (existingPoints.Add((payload.FlightId, payload.TimestampUtc.UtcTicks)))
            {
                db.FlightTrajectoryPoints.Add(new FlightTrajectoryPoint
                {
                    FlightId = payload.FlightId,
                    TimestampUtc = payload.TimestampUtc,
                    Latitude = payload.Latitude,
                    Longitude = payload.Longitude,
                    AltitudeFt = payload.AltitudeFt,
                    GroundSpeedKt = payload.GroundSpeedKt,
                    VerticalRateFpm = payload.VerticalRateFpm,
                    TrackDeg = payload.TrackDeg,
                    AccelerationKtPerSec = payload.AccelerationKtPerSec,
                    TurnRateDegPerSec = payload.TurnRateDegPerSec,
                    Phase = payload.Phase.Trim().ToUpperInvariant(),
                });
            }

            db.QueueInboxMessages.Add(new QueueInboxMessage
            {
                EventId = message.EventId,
                EventType = message.EventType,
                ReceivedAtUtc = now,
                FlightId = payload.FlightId,
                TimestampUtc = payload.TimestampUtc,
            });
        }

        // One SaveChanges = one PostgreSQL transaction for the whole batch.
        await db.SaveChangesAsync(ct);
        return (changed.Values.ToList(), rejected);
    }

    private static void DeclareTopology(IModel channel)
    {
        channel.ExchangeDeclare(Exchange, ExchangeType.Topic, durable: true);
        channel.ExchangeDeclare(DeadLetterExchange, ExchangeType.Topic, durable: true);
        channel.QueueDeclare(DeadLetterQueue, durable: true, exclusive: false, autoDelete: false);
        channel.QueueBind(DeadLetterQueue, DeadLetterExchange, RoutingKey);
        channel.QueueDeclare(Queue, durable: true, exclusive: false, autoDelete: false,
            arguments: new Dictionary<string, object>
            {
                ["x-dead-letter-exchange"] = DeadLetterExchange,
                ["x-dead-letter-routing-key"] = RoutingKey,
            });
        channel.QueueBind(Queue, Exchange, RoutingKey);
    }

    private static void Validate(FlightStateQueueEvent? message)
    {
        if (message is null || message.EventId == Guid.Empty || message.SchemaVersion != 1 ||
            message.EventType != RoutingKey || message.Data is null)
        {
            throw new PermanentMessageException("Message envelope is invalid or uses an unsupported schema.");
        }

        var state = message.Data;
        if (string.IsNullOrWhiteSpace(state.FlightId) || string.IsNullOrWhiteSpace(state.Phase) ||
            state.FlightId.Length > 50 || state.Phase.Length > 20 ||
            state.Latitude is < -90 or > 90 || state.Longitude is < -180 or > 180)
        {
            throw new PermanentMessageException("Flight-state payload violates database constraints.");
        }
    }

    private static FlightState ToEntity(FlightStateQueuePayload payload)
    {
        var state = new FlightState { FlightId = payload.FlightId.Trim() };
        Apply(state, payload);
        return state;
    }

    private static void Apply(FlightState state, FlightStateQueuePayload payload)
    {
        state.TimestampUtc = payload.TimestampUtc;
        state.Latitude = payload.Latitude;
        state.Longitude = payload.Longitude;
        state.AltitudeFt = payload.AltitudeFt;
        state.GroundSpeedKt = payload.GroundSpeedKt;
        state.VerticalRateFpm = payload.VerticalRateFpm;
        state.TrackDeg = payload.TrackDeg;
        state.AccelerationKtPerSec = payload.AccelerationKtPerSec;
        state.TurnRateDegPerSec = payload.TurnRateDegPerSec;
        state.Phase = payload.Phase.Trim().ToUpperInvariant();
    }

    private void DisposeConnection()
    {
        _channel?.Dispose();
        _channel = null;
        _connection?.Dispose();
        _connection = null;
    }

    private sealed class PermanentMessageException : Exception
    {
        public PermanentMessageException(string message, Exception? inner = null) : base(message, inner) { }
    }
}
