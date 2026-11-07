using System.ComponentModel.DataAnnotations;

namespace FlightIntelligenceBackend.Dtos;

public class CreateRouteDto
{
    [Required]
    public int OriginAirportId { get; set; }

    [Required]
    public int DestinationAirportId { get; set; }

    [Range(0.01, 50000.00)]
    public decimal DistanceKm { get; set; }
}

public class UpdateRouteDto
{
    [Required]
    public int OriginAirportId { get; set; }

    [Required]
    public int DestinationAirportId { get; set; }

    [Range(0.01, 50000.00)]
    public decimal DistanceKm { get; set; }
}

public class RouteResponseDto
{
    public int RouteId { get; set; }
    public int OriginAirportId { get; set; }
    public string? OriginAirportIcao { get; set; }
    public string? OriginAirportName { get; set; }
    public int DestinationAirportId { get; set; }
    public string? DestinationAirportIcao { get; set; }
    public string? DestinationAirportName { get; set; }
    public decimal DistanceKm { get; set; }
}
