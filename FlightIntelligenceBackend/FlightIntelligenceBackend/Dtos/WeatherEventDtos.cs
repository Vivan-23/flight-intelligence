using System.ComponentModel.DataAnnotations;

namespace FlightIntelligenceBackend.Dtos;

public class CreateWeatherEventDto
{
    [Required]
    [StringLength(40)]
    public string EventType { get; set; } = string.Empty;

    [Range(1, 5)]
    public short Severity { get; set; }

    public string? Description { get; set; }

    [Range(-90, 90)]
    public decimal CenterLatitude { get; set; }

    [Range(-180, 180)]
    public decimal CenterLongitude { get; set; }

    [Range(0.01, 20000.00)]
    public decimal RadiusKm { get; set; }

    [Required]
    public DateTimeOffset StartTimeUtc { get; set; }

    public DateTimeOffset? EndTimeUtc { get; set; }
}

public class UpdateWeatherEventDto
{
    [Required]
    [StringLength(40)]
    public string EventType { get; set; } = string.Empty;

    [Range(1, 5)]
    public short Severity { get; set; }

    public string? Description { get; set; }

    [Range(-90, 90)]
    public decimal CenterLatitude { get; set; }

    [Range(-180, 180)]
    public decimal CenterLongitude { get; set; }

    [Range(0.01, 20000.00)]
    public decimal RadiusKm { get; set; }

    [Required]
    public DateTimeOffset StartTimeUtc { get; set; }

    public DateTimeOffset? EndTimeUtc { get; set; }
}

public class WeatherEventResponseDto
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
