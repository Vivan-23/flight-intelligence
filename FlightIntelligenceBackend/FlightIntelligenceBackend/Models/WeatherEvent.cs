namespace FlightIntelligenceBackend.Models;

public class WeatherEvent
{
    public long WeatherEventId { get; set; }
    public string EventType { get; set; } = string.Empty;
    public short Severity { get; set; }
    public string? Description { get; set; }
    public decimal CenterLatitude { get; set; }
    public decimal CenterLongitude { get; set; }
    public decimal RadiusKm { get; set; }
    public DateTimeOffset StartTimeUtc { get; set; }
    public DateTimeOffset? EndTimeUtc { get; set; }
}
