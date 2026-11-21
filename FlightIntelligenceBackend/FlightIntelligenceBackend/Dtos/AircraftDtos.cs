using System.ComponentModel.DataAnnotations;

namespace FlightIntelligenceBackend.Dtos;

public class CreateAircraftDto
{
    [StringLength(20)]
    public string? Registration { get; set; }

    [Required]
    [StringLength(100)]
    public string Model { get; set; } = string.Empty;

    [StringLength(100)]
    public string? Manufacturer { get; set; }

    public int? AirlineId { get; set; }
}

public class UpdateAircraftDto
{
    [StringLength(20)]
    public string? Registration { get; set; }

    [Required]
    [StringLength(100)]
    public string Model { get; set; } = string.Empty;

    [StringLength(100)]
    public string? Manufacturer { get; set; }

    public int? AirlineId { get; set; }
}

public class AircraftResponseDto
{
    public int AircraftId { get; set; }
    public string? Registration { get; set; }
    public string Model { get; set; } = string.Empty;
    public string? Manufacturer { get; set; }
    public int? AirlineId { get; set; }
    public string? AirlineName { get; set; }
}
