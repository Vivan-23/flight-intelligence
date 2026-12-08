using System.ComponentModel.DataAnnotations;

namespace FlightIntelligenceBackend.Dtos;

public class CreateFlightEventDto
{
    [Required]
    [StringLength(50)]
    public string FlightId { get; set; } = string.Empty;

    [Required]
    [StringLength(30)]
    public string EventType { get; set; } = string.Empty;

    public DateTimeOffset? TimestampUtc { get; set; }

    public string? Description { get; set; }

    public string? MetadataJson { get; set; }
}

public class UpdateFlightEventDto
{
    [Required]
    [StringLength(30)]
    public string EventType { get; set; } = string.Empty;

    public DateTimeOffset? TimestampUtc { get; set; }

    public string? Description { get; set; }

    public string? MetadataJson { get; set; }
}

public class FlightEventResponseDto
{
    public long EventId { get; set; }
    public string FlightId { get; set; } = string.Empty;
    public string EventType { get; set; } = string.Empty;
    public DateTimeOffset TimestampUtc { get; set; }
    public string? Description { get; set; }
    public string? MetadataJson { get; set; }
}
