using System.ComponentModel.DataAnnotations;

namespace FlightIntelligenceBackend.Dtos;

public class CreateAirlineDto
{
    [Required]
    [StringLength(150)]
    public string Name { get; set; } = string.Empty;

    [StringLength(3)]
    public string? IataCode { get; set; }

    [StringLength(4)]
    public string? IcaoCode { get; set; }

    [StringLength(100)]
    public string? Country { get; set; }
}

public class UpdateAirlineDto
{
    [Required]
    [StringLength(150)]
    public string Name { get; set; } = string.Empty;

    [StringLength(3)]
    public string? IataCode { get; set; }

    [StringLength(4)]
    public string? IcaoCode { get; set; }

    [StringLength(100)]
    public string? Country { get; set; }
}

public class AirlineResponseDto
{
    public int AirlineId { get; set; }
    public string Name { get; set; } = string.Empty;
    public string? IataCode { get; set; }
    public string? IcaoCode { get; set; }
    public string? Country { get; set; }
}
