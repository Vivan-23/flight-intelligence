namespace FlightIntelligenceBackend.Models;

public class Route
{
    public int RouteId { get; set; }
    public int OriginAirportId { get; set; }
    public int DestinationAirportId { get; set; }
    public decimal DistanceKm { get; set; }

    // Navigation properties
    public Airport OriginAirport { get; set; } = null!;
    public Airport DestinationAirport { get; set; } = null!;
    public ICollection<FlightSchedule> FlightSchedules { get; set; } = new List<FlightSchedule>();
    public ICollection<Flight> Flights { get; set; } = new List<Flight>();
}
