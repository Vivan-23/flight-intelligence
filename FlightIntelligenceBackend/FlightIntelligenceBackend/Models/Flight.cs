namespace FlightIntelligenceBackend.Models;

public class Flight
{
    public string FlightId { get; set; } = string.Empty;
    public int? ScheduleId { get; set; }
    public string? BaseFlightId { get; set; }
    public int AirlineId { get; set; }
    public int? AircraftId { get; set; }
    public string FlightNumber { get; set; } = string.Empty;
    public int OriginAirportId { get; set; }
    public int DestinationAirportId { get; set; }
    public int? RouteId { get; set; }
    public DateTimeOffset ScheduledDepartureUtc { get; set; }
    public DateTimeOffset ScheduledArrivalUtc { get; set; }
    public DateTimeOffset? ActualDepartureUtc { get; set; }
    public DateTimeOffset? ActualArrivalUtc { get; set; }
    public string Status { get; set; } = "SCHEDULED";
    public int DelayMinutes { get; set; } = 0;
    public bool IsExtraFlight { get; set; } = false;
    public bool IsRerouted { get; set; } = false;
    public DateTimeOffset CreatedAtUtc { get; set; } = DateTimeOffset.UtcNow;

    // Navigation properties
    public FlightSchedule? Schedule { get; set; }
    public Flight? BaseFlight { get; set; }
    public ICollection<Flight> DerivedFlights { get; set; } = new List<Flight>();
    public Airline Airline { get; set; } = null!;
    public Aircraft? Aircraft { get; set; }
    public Airport OriginAirport { get; set; } = null!;
    public Airport DestinationAirport { get; set; } = null!;
    public Route? Route { get; set; }
    public FlightState? State { get; set; }
    public ICollection<FlightTrajectoryPoint> TrajectoryPoints { get; set; } = new List<FlightTrajectoryPoint>();
    public ICollection<FlightEvent> Events { get; set; } = new List<FlightEvent>();
}
