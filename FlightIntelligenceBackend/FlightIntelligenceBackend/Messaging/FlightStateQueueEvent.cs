namespace FlightIntelligenceBackend.Messaging;

public sealed class FlightStateQueueEvent
{
    public Guid EventId { get; init; }
    public string EventType { get; init; } = string.Empty;
    public int SchemaVersion { get; init; }
    public DateTimeOffset PublishedAtUtc { get; init; }
    public FlightStateQueuePayload? Data { get; init; }
}

public sealed class FlightStateQueuePayload
{
    public string FlightId { get; init; } = string.Empty;
    public DateTimeOffset TimestampUtc { get; init; }
    public decimal Latitude { get; init; }
    public decimal Longitude { get; init; }
    public decimal? AltitudeFt { get; init; }
    public decimal? GroundSpeedKt { get; init; }
    public decimal? VerticalRateFpm { get; init; }
    public decimal? TrackDeg { get; init; }
    public decimal? AccelerationKtPerSec { get; init; }
    public decimal? TurnRateDegPerSec { get; init; }
    public string Phase { get; init; } = string.Empty;
}
