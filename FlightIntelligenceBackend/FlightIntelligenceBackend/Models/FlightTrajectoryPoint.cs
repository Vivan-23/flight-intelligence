namespace FlightIntelligenceBackend.Models;

public class FlightTrajectoryPoint
{
    public long TrajectoryPointId { get; set; }
    public string FlightId { get; set; } = string.Empty;
    public DateTimeOffset TimestampUtc { get; set; }
    public decimal Latitude { get; set; }
    public decimal Longitude { get; set; }
    public decimal? AltitudeFt { get; set; }
    public decimal? GroundSpeedKt { get; set; }
    public decimal? VerticalRateFpm { get; set; }
    public decimal? TrackDeg { get; set; }
    public decimal? AccelerationKtPerSec { get; set; }
    public decimal? TurnRateDegPerSec { get; set; }
    public string Phase { get; set; } = string.Empty;

    // Navigation property
    public Flight Flight { get; set; } = null!;
}
