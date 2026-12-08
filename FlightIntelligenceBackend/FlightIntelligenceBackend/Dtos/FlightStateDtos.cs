using System.ComponentModel.DataAnnotations;

namespace FlightIntelligenceBackend.Dtos;

public class CreateFlightStateDto
{
    [Required]
    [StringLength(50)]
    public string FlightId { get; set; } = string.Empty;

    [Required]
    public DateTimeOffset TimestampUtc { get; set; }

    [Range(-90, 90)]
    public decimal Latitude { get; set; }

    [Range(-180, 180)]
    public decimal Longitude { get; set; }

    public decimal? AltitudeFt { get; set; }
    public decimal? GroundSpeedKt { get; set; }
    public decimal? VerticalRateFpm { get; set; }
    public decimal? TrackDeg { get; set; }
    public decimal? AccelerationKtPerSec { get; set; }
    public decimal? TurnRateDegPerSec { get; set; }

    [Required]
    [StringLength(20)]
    public string Phase { get; set; } = string.Empty;
}

public class UpdateFlightStateDto
{
    [Required]
    public DateTimeOffset TimestampUtc { get; set; }

    [Range(-90, 90)]
    public decimal Latitude { get; set; }

    [Range(-180, 180)]
    public decimal Longitude { get; set; }

    public decimal? AltitudeFt { get; set; }
    public decimal? GroundSpeedKt { get; set; }
    public decimal? VerticalRateFpm { get; set; }
    public decimal? TrackDeg { get; set; }
    public decimal? AccelerationKtPerSec { get; set; }
    public decimal? TurnRateDegPerSec { get; set; }

    [Required]
    [StringLength(20)]
    public string Phase { get; set; } = string.Empty;
}

public class FlightStateResponseDto
{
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
}

/// <summary>
/// The small, current-only dataset needed to draw the live map.  This avoids
/// making the dashboard download completed and future scheduled flights.
/// </summary>
public class LiveFlightSnapshotResponseDto
{
    public DateTimeOffset? AsOfUtc { get; set; }
    public IReadOnlyList<FlightResponseDto> Flights { get; set; } = [];
    public IReadOnlyList<FlightStateResponseDto> States { get; set; } = [];
}
