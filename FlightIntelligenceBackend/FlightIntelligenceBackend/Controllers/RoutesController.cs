using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Controllers;

[ApiController]
[Route("api/routes")]
public class RoutesController : ControllerBase
{
    private readonly IRouteService _routeService;
    private readonly ILogger<RoutesController> _logger;

    public RoutesController(IRouteService routeService, ILogger<RoutesController> logger)
    {
        _routeService = routeService;
        _logger = logger;
    }

    [HttpGet]
    [ProducesResponseType(typeof(PagedResult<RouteResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<RouteResponseDto>>> GetAll(
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _routeService.GetAllAsync(page, pageSize, ct);
        return Ok(result);
    }

    [HttpGet("{id:int}")]
    [ProducesResponseType(typeof(RouteResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<RouteResponseDto>> GetById(int id, CancellationToken ct = default)
    {
        var result = await _routeService.GetByIdAsync(id, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Route with ID {id} not found." });
        }
        return Ok(result);
    }

    [HttpGet("find")]
    [ProducesResponseType(typeof(RouteResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<RouteResponseDto>> GetByAirports(
        [FromQuery] int originAirportId,
        [FromQuery] int destinationAirportId,
        CancellationToken ct = default)
    {
        var result = await _routeService.GetByAirportsAsync(originAirportId, destinationAirportId, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Route from airport {originAirportId} to {destinationAirportId} not found." });
        }
        return Ok(result);
    }

    [HttpPost]
    [ProducesResponseType(typeof(RouteResponseDto), StatusCodes.Status201Created)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<RouteResponseDto>> Create([FromBody] CreateRouteDto dto, CancellationToken ct = default)
    {
        try
        {
            var created = await _routeService.CreateAsync(dto, ct);
            return CreatedAtAction(nameof(GetById), new { id = created.RouteId }, created);
        }
        catch (ArgumentException ex)
        {
            return BadRequest(new { message = ex.Message });
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to create route: {Message}", ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Route could not be created because this airport pair already exists or referenced airports do not exist." });
        }
    }

    [HttpPut("{id:int}")]
    [ProducesResponseType(typeof(RouteResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<RouteResponseDto>> Update(int id, [FromBody] UpdateRouteDto dto, CancellationToken ct = default)
    {
        try
        {
            var updated = await _routeService.UpdateAsync(id, dto, ct);
            if (updated is null)
            {
                return NotFound(new { message = $"Route with ID {id} not found." });
            }
            return Ok(updated);
        }
        catch (ArgumentException ex)
        {
            return BadRequest(new { message = ex.Message });
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to update route {Id}: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Route could not be updated because this airport pair already exists or referenced airports do not exist." });
        }
    }

    [HttpDelete("{id:int}")]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<IActionResult> Delete(int id, CancellationToken ct = default)
    {
        try
        {
            var deleted = await _routeService.DeleteAsync(id, ct);
            if (!deleted)
            {
                return NotFound(new { message = $"Route with ID {id} not found." });
            }
            return NoContent();
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Cannot delete route {Id}: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Route cannot be deleted because it is referenced by existing flight schedules or flights." });
        }
    }
}
