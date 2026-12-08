namespace FlightIntelligenceBackend.Models;

public class Aircraft
{
    public int AircraftId { get; set; }
    public string? Registration { get; set; }
    public string Model { get; set; } = string.Empty;
    public string? Manufacturer { get; set; }
    public int? AirlineId { get; set; }

    // Navigation properties
    public Airline? Airline { get; set; }
    public ICollection<FlightSchedule> FlightSchedules { get; set; } = new List<FlightSchedule>();
    public ICollection<Flight> Flights { get; set; } = new List<Flight>();
}
