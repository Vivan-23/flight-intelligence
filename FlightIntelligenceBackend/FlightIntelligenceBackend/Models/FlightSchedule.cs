namespace FlightIntelligenceBackend.Models;

public class FlightSchedule
{
    public int ScheduleId { get; set; }
    public string FlightNumber { get; set; } = string.Empty;
    public int AirlineId { get; set; }
    public int? AircraftId { get; set; }
    public int RouteId { get; set; }
    public DateTimeOffset ScheduledDepartureUtc { get; set; }
    public DateTimeOffset ScheduledArrivalUtc { get; set; }
    public short OperatingDays { get; set; }
    public DateOnly EffectiveFrom { get; set; }
    public DateOnly? EffectiveTo { get; set; }

    // Navigation properties
    public Airline Airline { get; set; } = null!;
    public Aircraft? Aircraft { get; set; }
    public Route Route { get; set; } = null!;
    public ICollection<Flight> Flights { get; set; } = new List<Flight>();
}
