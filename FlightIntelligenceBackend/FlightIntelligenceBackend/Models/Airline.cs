namespace FlightIntelligenceBackend.Models;

public class Airline
{
    public int AirlineId { get; set; }
    public string Name { get; set; } = string.Empty;
    public string? IataCode { get; set; }
    public string? IcaoCode { get; set; }
    public string? Country { get; set; }

    // Navigation properties
    public ICollection<Aircraft> Aircraft { get; set; } = new List<Aircraft>();
    public ICollection<FlightSchedule> FlightSchedules { get; set; } = new List<FlightSchedule>();
    public ICollection<Flight> Flights { get; set; } = new List<Flight>();
}
