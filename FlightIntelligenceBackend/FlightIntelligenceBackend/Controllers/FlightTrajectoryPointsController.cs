using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Controllers;

[ApiController]
[Route("api/flight-trajectory-points")]
public class FlightTrajectoryPointsController : ControllerBase
{
    private readonly IFlightTrajectoryPointService _trajectoryService;
    private readonly ILogger<FlightTrajectoryPointsController> _logger;

    public FlightTrajectoryPointsController(IFlightTrajectoryPointService trajectoryService, ILogger<FlightTrajectoryPointsController> logger)
    {
        _trajectoryService = trajectoryService;
        _logger = logger;
    }

    [HttpGet]
    [ProducesResponseType(typeof(PagedResult<FlightTrajectoryPointResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<FlightTrajectoryPointResponseDto>>> GetAll(
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _trajectoryService.GetAllAsync(page, pageSize, ct);
        return Ok(result);
    }

    [HttpGet("flight/{flightId}/covered-path")]
    public async Task<IActionResult> GetCoveredPath(
        string flightId,
        [FromServices] FlightIntelligenceBackend.Data.FlightIntelligenceDbContext db,
        CancellationToken ct)
    {
        var points = await db.FlightTrajectoryPoints.AsNoTracking()
            .Where(p => p.FlightId == flightId)
            .OrderBy(p => p.TimestampUtc)
            .Select(p => new { p.TimestampUtc, p.Latitude, p.Longitude, p.AltitudeFt, p.GroundSpeedKt, p.VerticalRateFpm })
            .ToListAsync(ct);
        return Ok(points);
    }

    [HttpGet("{id:long}")]
    [ProducesResponseType(typeof(FlightTrajectoryPointResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<FlightTrajectoryPointResponseDto>> GetById(long id, CancellationToken ct = default)
    {
        var result = await _trajectoryService.GetByIdAsync(id, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Trajectory point with ID {id} not found." });
        }
        return Ok(result);
    }

    [HttpGet("flight/{flightId}")]
    [ProducesResponseType(typeof(IReadOnlyList<FlightTrajectoryPointResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<IReadOnlyList<FlightTrajectoryPointResponseDto>>> GetByFlightId(
        string flightId,
        [FromQuery] int limit = 500,
        CancellationToken ct = default)
    {
        var result = await _trajectoryService.GetByFlightIdAsync(flightId, limit, ct);
        return Ok(result);
    }

    [HttpPost]
    [ProducesResponseType(typeof(FlightTrajectoryPointResponseDto), StatusCodes.Status201Created)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<FlightTrajectoryPointResponseDto>> Create(
        [FromBody] CreateFlightTrajectoryPointDto dto,
        CancellationToken ct = default)
    {
        try
        {
            var created = await _trajectoryService.CreateAsync(dto, ct);
            return CreatedAtAction(nameof(GetById), new { id = created.TrajectoryPointId }, created);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to create trajectory point for flight {FlightId}: {Message}", dto.FlightId, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Trajectory point could not be created. Ensure flight exists and (flight_id, timestamp_utc) is unique." });
        }
    }

    [HttpPut("{id:long}")]
    [ProducesResponseType(typeof(FlightTrajectoryPointResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<FlightTrajectoryPointResponseDto>> Update(
        long id,
        [FromBody] UpdateFlightTrajectoryPointDto dto,
        CancellationToken ct = default)
    {
        try
        {
            var updated = await _trajectoryService.UpdateAsync(id, dto, ct);
            if (updated is null)
            {
                return NotFound(new { message = $"Trajectory point with ID {id} not found." });
            }
            return Ok(updated);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to update trajectory point {Id}: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Trajectory point could not be updated due to database constraint violation." });
        }
    }

    [HttpDelete("{id:long}")]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> Delete(long id, CancellationToken ct = default)
    {
        var deleted = await _trajectoryService.DeleteAsync(id, ct);
        if (!deleted)
        {
            return NotFound(new { message = $"Trajectory point with ID {id} not found." });
        }
        return NoContent();
    }
}
