using System.ComponentModel.DataAnnotations;

namespace FlightIntelligenceBackend.Dtos;

public class CreateFlightDto
{
    [Required]
    [StringLength(50)]
    public string FlightId { get; set; } = string.Empty;

    public int? ScheduleId { get; set; }

    [StringLength(50)]
    public string? BaseFlightId { get; set; }

    [Required]
    public int AirlineId { get; set; }

    public int? AircraftId { get; set; }

    [Required]
    [StringLength(20)]
    public string FlightNumber { get; set; } = string.Empty;

    [Required]
    public int OriginAirportId { get; set; }

    [Required]
    public int DestinationAirportId { get; set; }

    public int? RouteId { get; set; }

    [Required]
    public DateTimeOffset ScheduledDepartureUtc { get; set; }

    [Required]
    public DateTimeOffset ScheduledArrivalUtc { get; set; }

    public DateTimeOffset? ActualDepartureUtc { get; set; }

    public DateTimeOffset? ActualArrivalUtc { get; set; }

    [StringLength(20)]
    public string Status { get; set; } = "SCHEDULED";

    public int DelayMinutes { get; set; } = 0;

    public bool IsExtraFlight { get; set; } = false;

    public bool IsRerouted { get; set; } = false;
}

public class UpdateFlightDto
{
    public int? ScheduleId { get; set; }

    [StringLength(50)]
    public string? BaseFlightId { get; set; }

    [Required]
    public int AirlineId { get; set; }

    public int? AircraftId { get; set; }

    [Required]
    [StringLength(20)]
    public string FlightNumber { get; set; } = string.Empty;

    [Required]
    public int OriginAirportId { get; set; }

    [Required]
    public int DestinationAirportId { get; set; }

    public int? RouteId { get; set; }

    [Required]
    public DateTimeOffset ScheduledDepartureUtc { get; set; }

    [Required]
    public DateTimeOffset ScheduledArrivalUtc { get; set; }

    public DateTimeOffset? ActualDepartureUtc { get; set; }

    public DateTimeOffset? ActualArrivalUtc { get; set; }

    [Required]
    [StringLength(20)]
    public string Status { get; set; } = "SCHEDULED";

    public int DelayMinutes { get; set; } = 0;

    public bool IsExtraFlight { get; set; } = false;

    public bool IsRerouted { get; set; } = false;
}

public class FlightResponseDto
{
    public string FlightId { get; set; } = string.Empty;
    public int? ScheduleId { get; set; }
    public string? BaseFlightId { get; set; }
    public int AirlineId { get; set; }
    public string? AirlineName { get; set; }
    public int? AircraftId { get; set; }
    public string? AircraftRegistration { get; set; }
    public string FlightNumber { get; set; } = string.Empty;
    public int OriginAirportId { get; set; }
    public string? OriginAirportIcao { get; set; }
    public int DestinationAirportId { get; set; }
    public string? DestinationAirportIcao { get; set; }
    public int? RouteId { get; set; }
    public DateTimeOffset ScheduledDepartureUtc { get; set; }
    public DateTimeOffset ScheduledArrivalUtc { get; set; }
    public DateTimeOffset? ActualDepartureUtc { get; set; }
    public DateTimeOffset? ActualArrivalUtc { get; set; }
    public string Status { get; set; } = string.Empty;
    public int DelayMinutes { get; set; }
    public bool IsExtraFlight { get; set; }
    public bool IsRerouted { get; set; }
    public DateTimeOffset CreatedAtUtc { get; set; }
}
