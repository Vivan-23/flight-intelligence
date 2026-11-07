namespace FlightIntelligenceBackend.Models;

/// <summary>Records accepted broker event IDs so redelivery is harmless.</summary>
public class QueueInboxMessage
{
    public Guid EventId { get; set; }
    public string EventType { get; set; } = string.Empty;
    public DateTimeOffset ReceivedAtUtc { get; set; }
}
