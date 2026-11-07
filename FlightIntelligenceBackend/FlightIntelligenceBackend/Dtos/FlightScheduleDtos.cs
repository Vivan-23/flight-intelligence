using System.ComponentModel.DataAnnotations;

namespace FlightIntelligenceBackend.Dtos;

public class CreateFlightScheduleDto
{
    [Required]
    [StringLength(20)]
    public string FlightNumber { get; set; } = string.Empty;

    [Required]
    public int AirlineId { get; set; }

    public int? AircraftId { get; set; }

    [Required]
    public int RouteId { get; set; }

    [Required]
    public DateTimeOffset ScheduledDepartureUtc { get; set; }

    [Required]
    public DateTimeOffset ScheduledArrivalUtc { get; set; }

    [Range(1, 127)]
    public short OperatingDays { get; set; }

    [Required]
    public DateOnly EffectiveFrom { get; set; }

    public DateOnly? EffectiveTo { get; set; }
}

public class UpdateFlightScheduleDto
{
    [Required]
    [StringLength(20)]
    public string FlightNumber { get; set; } = string.Empty;

    [Required]
    public int AirlineId { get; set; }

    public int? AircraftId { get; set; }

    [Required]
    public int RouteId { get; set; }

    [Required]
    public DateTimeOffset ScheduledDepartureUtc { get; set; }

    [Required]
    public DateTimeOffset ScheduledArrivalUtc { get; set; }

    [Range(1, 127)]
    public short OperatingDays { get; set; }

    [Required]
    public DateOnly EffectiveFrom { get; set; }

    public DateOnly? EffectiveTo { get; set; }
}

public class FlightScheduleResponseDto
{
    public int ScheduleId { get; set; }
    public string FlightNumber { get; set; } = string.Empty;
    public int AirlineId { get; set; }
    public string? AirlineName { get; set; }
    public int? AircraftId { get; set; }
    public string? AircraftModel { get; set; }
    public int RouteId { get; set; }
    public DateTimeOffset ScheduledDepartureUtc { get; set; }
    public DateTimeOffset ScheduledArrivalUtc { get; set; }
    public short OperatingDays { get; set; }
    public DateOnly EffectiveFrom { get; set; }
    public DateOnly? EffectiveTo { get; set; }
}
