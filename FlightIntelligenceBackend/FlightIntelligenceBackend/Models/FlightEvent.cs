namespace FlightIntelligenceBackend.Models;

public class FlightEvent
{
    public long EventId { get; set; }
    public string FlightId { get; set; } = string.Empty;
    public string EventType { get; set; } = string.Empty;
    public DateTimeOffset TimestampUtc { get; set; } = DateTimeOffset.UtcNow;
    public string? Description { get; set; }
    public string? MetadataJson { get; set; }

    // Navigation property
    public Flight Flight { get; set; } = null!;
}
