namespace FlightIntelligenceBackend.Models;

public class Airport
{
    public int AirportId { get; set; }
    public string IcaoCode { get; set; } = string.Empty;
    public string? IataCode { get; set; }
    public string Name { get; set; } = string.Empty;
    public string? City { get; set; }
    public string? Country { get; set; }
    public decimal Latitude { get; set; }
    public decimal Longitude { get; set; }
    public string? TimeZone { get; set; }
    public int? ElevationFt { get; set; }

    // Navigation properties
    public ICollection<Route> OriginRoutes { get; set; } = new List<Route>();
    public ICollection<Route> DestinationRoutes { get; set; } = new List<Route>();
    public ICollection<Flight> DepartingFlights { get; set; } = new List<Flight>();
    public ICollection<Flight> ArrivingFlights { get; set; } = new List<Flight>();
}
