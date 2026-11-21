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

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                ConnectAndConsume();
                _logger.LogInformation("RabbitMQ consumer is listening on {Queue}", Queue);
                await Task.Delay(Timeout.InfiniteTimeSpan, stoppingToken);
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
                DisposeConnection();
            }
        }
    }

    private void ConnectAndConsume()
    {
        _connection = _factory.CreateConnection();
        _channel = _connection.CreateModel();
        DeclareTopology(_channel);
        _channel.BasicQos(prefetchSize: 0, prefetchCount: 1, global: false);

        var consumer = new EventingBasicConsumer(_channel);
        consumer.Received += HandleDelivery;
        _channel.BasicConsume(queue: Queue, autoAck: false, consumer: consumer);
    }

    private void HandleDelivery(object? sender, BasicDeliverEventArgs delivery)
    {
        try
        {
            PersistAsync(delivery.Body.ToArray(), CancellationToken.None).GetAwaiter().GetResult();
            _channel!.BasicAck(delivery.DeliveryTag, multiple: false);
        }
        catch (PermanentMessageException ex)
        {
            _logger.LogWarning(ex, "Rejecting invalid RabbitMQ message {MessageId} to dead-letter queue", delivery.BasicProperties.MessageId);
            _channel!.BasicReject(delivery.DeliveryTag, requeue: false);
        }
        catch (Exception ex)
        {
            _logger.LogError(ex, "Database persistence failed for RabbitMQ message {MessageId}; message will be retried", delivery.BasicProperties.MessageId);
            _channel!.BasicNack(delivery.DeliveryTag, multiple: false, requeue: true);
        }
    }

    private async Task PersistAsync(byte[] body, CancellationToken ct)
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
        var payload = message!.Data!;

        await using var scope = _scopeFactory.CreateAsyncScope();
        var db = scope.ServiceProvider.GetRequiredService<FlightIntelligenceDbContext>();

        if (await db.QueueInboxMessages.AnyAsync(x => x.EventId == message.EventId, ct))
        {
            return;
        }

        if (!await db.Flights.AnyAsync(x => x.FlightId == payload.FlightId, ct))
        {
            throw new PermanentMessageException($"Flight '{payload.FlightId}' does not exist.");
        }

        var state = await db.FlightStates.SingleOrDefaultAsync(x => x.FlightId == payload.FlightId, ct);
        var shouldBroadcast = false;
        if (state is null)
        {
            state = ToEntity(payload);
            db.FlightStates.Add(state);
            shouldBroadcast = true;
        }
        else if (payload.TimestampUtc >= state.TimestampUtc)
        {
            Apply(state, payload);
            shouldBroadcast = true;
        }

        // Persist every observed point, including late deliveries, atomically with the inbox.
        if (!await db.FlightTrajectoryPoints.AnyAsync(p =>
            p.FlightId == payload.FlightId && p.TimestampUtc == payload.TimestampUtc, ct))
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
            ReceivedAtUtc = DateTimeOffset.UtcNow,
            FlightId = payload.FlightId,
            TimestampUtc = payload.TimestampUtc,
        });

        // EF Core wraps this unit of work in a transaction for PostgreSQL.
        await db.SaveChangesAsync(ct);

        if (shouldBroadcast)
        {
            try
            {
                await _realtimePublisher.PublishCommittedAsync(state!, ct);
            }
            catch (Exception ex) when (!ct.IsCancellationRequested)
            {
                // The database commit already succeeded. Requeuing cannot
                // retry this broadcast: the inbox correctly deduplicates the
                // event. Clients must refetch the current snapshot on reconnect.
                _logger.LogError(ex, "Could not broadcast committed state for {FlightId}; clients must resync", state!.FlightId);
            }
        }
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
