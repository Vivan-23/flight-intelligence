using System.ComponentModel.DataAnnotations;

namespace FlightIntelligenceBackend.Dtos;

public class CreateAirportDto
{
    [Required]
    [StringLength(4, MinimumLength = 3)]
    public string IcaoCode { get; set; } = string.Empty;

    [StringLength(3, MinimumLength = 3)]
    public string? IataCode { get; set; }

    [Required]
    [StringLength(150)]
    public string Name { get; set; } = string.Empty;

    [StringLength(100)]
    public string? City { get; set; }

    [StringLength(100)]
    public string? Country { get; set; }

    [Range(-90, 90)]
    public decimal Latitude { get; set; }

    [Range(-180, 180)]
    public decimal Longitude { get; set; }

    [StringLength(100)]
    public string? TimeZone { get; set; }

    public int? ElevationFt { get; set; }
}

public class UpdateAirportDto
{
    [Required]
    [StringLength(4, MinimumLength = 3)]
    public string IcaoCode { get; set; } = string.Empty;

    [StringLength(3, MinimumLength = 3)]
    public string? IataCode { get; set; }

    [Required]
    [StringLength(150)]
    public string Name { get; set; } = string.Empty;

    [StringLength(100)]
    public string? City { get; set; }

    [StringLength(100)]
    public string? Country { get; set; }

    [Range(-90, 90)]
    public decimal Latitude { get; set; }

    [Range(-180, 180)]
    public decimal Longitude { get; set; }

    [StringLength(100)]
    public string? TimeZone { get; set; }

    public int? ElevationFt { get; set; }
}

public class AirportResponseDto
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
}
