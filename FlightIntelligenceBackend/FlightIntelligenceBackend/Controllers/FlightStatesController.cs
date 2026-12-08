using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Controllers;

[ApiController]
[Route("api/flight-states")]
public class FlightStatesController : ControllerBase
{
    private readonly IFlightStateService _flightStateService;
    private readonly ILogger<FlightStatesController> _logger;

    public FlightStatesController(IFlightStateService flightStateService, ILogger<FlightStatesController> logger)
    {
        _flightStateService = flightStateService;
        _logger = logger;
    }

    [HttpGet]
    [ProducesResponseType(typeof(PagedResult<FlightStateResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<FlightStateResponseDto>>> GetAll(
        [FromQuery] string? runPrefix = null,
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _flightStateService.GetAllAsync(page, pageSize, ct, runPrefix);
        return Ok(result);
    }

    [HttpGet("live-snapshot")]
    [ProducesResponseType(typeof(LiveFlightSnapshotResponseDto), StatusCodes.Status200OK)]
    public async Task<ActionResult<LiveFlightSnapshotResponseDto>> GetLiveSnapshot(
        [FromQuery] string? runPrefix = null,
        CancellationToken ct = default)
    {
        return Ok(await _flightStateService.GetLiveSnapshotAsync(ct, runPrefix));
    }

    [HttpGet("{flightId}")]
    [ProducesResponseType(typeof(FlightStateResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<FlightStateResponseDto>> GetByFlightId(string flightId, CancellationToken ct = default)
    {
        var result = await _flightStateService.GetByFlightIdAsync(flightId, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Current state for flight '{flightId}' not found." });
        }
        return Ok(result);
    }

    [HttpPost]
    [ProducesResponseType(typeof(FlightStateResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status201Created)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<FlightStateResponseDto>> CreateOrUpdate([FromBody] CreateFlightStateDto dto, CancellationToken ct = default)
    {
        try
        {
            var result = await _flightStateService.CreateOrUpdateAsync(dto, ct);
            return Ok(result);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to set flight state for {FlightId}: {Message}", dto.FlightId, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Could not record flight state. Verify the flight exists and parameters are within valid constraints." });
        }
    }

    [HttpPut("{flightId}")]
    [ProducesResponseType(typeof(FlightStateResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<FlightStateResponseDto>> Update(string flightId, [FromBody] UpdateFlightStateDto dto, CancellationToken ct = default)
    {
        try
        {
            var updated = await _flightStateService.UpdateAsync(flightId, dto, ct);
            if (updated is null)
            {
                return NotFound(new { message = $"Current state for flight '{flightId}' not found." });
            }
            return Ok(updated);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to update flight state {FlightId}: {Message}", flightId, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Could not update flight state due to database constraint violation." });
        }
    }

    [HttpDelete("{flightId}")]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> Delete(string flightId, CancellationToken ct = default)
    {
        var deleted = await _flightStateService.DeleteAsync(flightId, ct);
        if (!deleted)
        {
            return NotFound(new { message = $"Current state for flight '{flightId}' not found." });
        }
        return NoContent();
    }
}
