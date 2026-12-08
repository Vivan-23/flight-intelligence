namespace FlightIntelligenceBackend.Models;

/// <summary>Records accepted broker event IDs so redelivery is harmless.</summary>
public class QueueInboxMessage
{
    public Guid EventId { get; set; }
    public string EventType { get; set; } = string.Empty;
    public DateTimeOffset ReceivedAtUtc { get; set; }
    // Identify which observation the event carried, so checkpoint recovery
    // can forget exactly the events whose telemetry it trims and accept their
    // deterministic replays (which reuse the same event IDs).
    public string? FlightId { get; set; }
    public DateTimeOffset? TimestampUtc { get; set; }
}
