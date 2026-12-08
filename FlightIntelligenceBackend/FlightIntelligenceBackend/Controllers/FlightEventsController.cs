using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Controllers;

[ApiController]
[Route("api/flight-events")]
public class FlightEventsController : ControllerBase
{
    private readonly IFlightEventService _eventService;
    private readonly ILogger<FlightEventsController> _logger;

    public FlightEventsController(IFlightEventService eventService, ILogger<FlightEventsController> logger)
    {
        _eventService = eventService;
        _logger = logger;
    }

    [HttpGet]
    [ProducesResponseType(typeof(PagedResult<FlightEventResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<FlightEventResponseDto>>> GetAll(
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _eventService.GetAllAsync(page, pageSize, ct);
        return Ok(result);
    }

    [HttpGet("{id:long}")]
    [ProducesResponseType(typeof(FlightEventResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<FlightEventResponseDto>> GetById(long id, CancellationToken ct = default)
    {
        var result = await _eventService.GetByIdAsync(id, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Flight event with ID {id} not found." });
        }
        return Ok(result);
    }

    [HttpGet("flight/{flightId}")]
    [ProducesResponseType(typeof(IReadOnlyList<FlightEventResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<IReadOnlyList<FlightEventResponseDto>>> GetByFlightId(
        string flightId,
        [FromQuery] int limit = 200,
        CancellationToken ct = default)
    {
        var result = await _eventService.GetByFlightIdAsync(flightId, limit, ct);
        return Ok(result);
    }

    [HttpPost]
    [ProducesResponseType(typeof(FlightEventResponseDto), StatusCodes.Status201Created)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<FlightEventResponseDto>> Create([FromBody] CreateFlightEventDto dto, CancellationToken ct = default)
    {
        try
        {
            var created = await _eventService.CreateAsync(dto, ct);
            return CreatedAtAction(nameof(GetById), new { id = created.EventId }, created);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to create flight event for flight {FlightId}: {Message}", dto.FlightId, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Flight event could not be created. Ensure the referenced flight exists and the event type is valid." });
        }
    }

    [HttpPut("{id:long}")]
    [ProducesResponseType(typeof(FlightEventResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<FlightEventResponseDto>> Update(long id, [FromBody] UpdateFlightEventDto dto, CancellationToken ct = default)
    {
        try
        {
            var updated = await _eventService.UpdateAsync(id, dto, ct);
            if (updated is null)
            {
                return NotFound(new { message = $"Flight event with ID {id} not found." });
            }
            return Ok(updated);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to update flight event {Id}: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Flight event could not be updated due to database constraint violation." });
        }
    }

    [HttpDelete("{id:long}")]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> Delete(long id, CancellationToken ct = default)
    {
        var deleted = await _eventService.DeleteAsync(id, ct);
        if (!deleted)
        {
            return NotFound(new { message = $"Flight event with ID {id} not found." });
        }
        return NoContent();
    }
}
