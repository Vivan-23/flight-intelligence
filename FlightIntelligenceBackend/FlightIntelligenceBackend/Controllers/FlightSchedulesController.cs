using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Controllers;

[ApiController]
[Route("api/flight-schedules")]
public class FlightSchedulesController : ControllerBase
{
    private readonly IFlightScheduleService _scheduleService;
    private readonly ILogger<FlightSchedulesController> _logger;

    public FlightSchedulesController(IFlightScheduleService scheduleService, ILogger<FlightSchedulesController> logger)
    {
        _scheduleService = scheduleService;
        _logger = logger;
    }

    [HttpGet]
    [ProducesResponseType(typeof(PagedResult<FlightScheduleResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<FlightScheduleResponseDto>>> GetAll(
        [FromQuery] int? airlineId = null,
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _scheduleService.GetAllAsync(airlineId, page, pageSize, ct);
        return Ok(result);
    }

    [HttpGet("{id:int}")]
    [ProducesResponseType(typeof(FlightScheduleResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<FlightScheduleResponseDto>> GetById(int id, CancellationToken ct = default)
    {
        var result = await _scheduleService.GetByIdAsync(id, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Flight schedule with ID {id} not found." });
        }
        return Ok(result);
    }

    [HttpPost]
    [ProducesResponseType(typeof(FlightScheduleResponseDto), StatusCodes.Status201Created)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<FlightScheduleResponseDto>> Create([FromBody] CreateFlightScheduleDto dto, CancellationToken ct = default)
    {
        try
        {
            var created = await _scheduleService.CreateAsync(dto, ct);
            return CreatedAtAction(nameof(GetById), new { id = created.ScheduleId }, created);
        }
        catch (ArgumentException ex)
        {
            return BadRequest(new { message = ex.Message });
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to create flight schedule: {Message}", ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Flight schedule could not be created due to invalid foreign key references or constraint violation." });
        }
    }

    [HttpPut("{id:int}")]
    [ProducesResponseType(typeof(FlightScheduleResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<FlightScheduleResponseDto>> Update(int id, [FromBody] UpdateFlightScheduleDto dto, CancellationToken ct = default)
    {
        try
        {
            var updated = await _scheduleService.UpdateAsync(id, dto, ct);
            if (updated is null)
            {
                return NotFound(new { message = $"Flight schedule with ID {id} not found." });
            }
            return Ok(updated);
        }
        catch (ArgumentException ex)
        {
            return BadRequest(new { message = ex.Message });
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to update flight schedule {Id}: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Flight schedule could not be updated due to invalid foreign key references or constraint violation." });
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
            var deleted = await _scheduleService.DeleteAsync(id, ct);
            if (!deleted)
            {
                return NotFound(new { message = $"Flight schedule with ID {id} not found." });
            }
            return NoContent();
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Cannot delete flight schedule {Id}: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Flight schedule cannot be deleted because it is referenced by existing flight records." });
        }
    }
}
