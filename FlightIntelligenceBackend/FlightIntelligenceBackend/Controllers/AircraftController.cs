using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Controllers;

[ApiController]
[Route("api/aircraft")]
public class AircraftController : ControllerBase
{
    private readonly IAircraftService _aircraftService;
    private readonly ILogger<AircraftController> _logger;

    public AircraftController(IAircraftService aircraftService, ILogger<AircraftController> logger)
    {
        _aircraftService = aircraftService;
        _logger = logger;
    }

    [HttpGet]
    [ProducesResponseType(typeof(PagedResult<AircraftResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<AircraftResponseDto>>> GetAll(
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _aircraftService.GetAllAsync(page, pageSize, ct);
        return Ok(result);
    }

    [HttpGet("{id:int}")]
    [ProducesResponseType(typeof(AircraftResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<AircraftResponseDto>> GetById(int id, CancellationToken ct = default)
    {
        var result = await _aircraftService.GetByIdAsync(id, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Aircraft with ID {id} not found." });
        }
        return Ok(result);
    }

    [HttpGet("by-registration/{registration}")]
    [ProducesResponseType(typeof(AircraftResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<AircraftResponseDto>> GetByRegistration(string registration, CancellationToken ct = default)
    {
        var result = await _aircraftService.GetByRegistrationAsync(registration, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Aircraft with registration '{registration}' not found." });
        }
        return Ok(result);
    }

    [HttpPost]
    [ProducesResponseType(typeof(AircraftResponseDto), StatusCodes.Status201Created)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<AircraftResponseDto>> Create([FromBody] CreateAircraftDto dto, CancellationToken ct = default)
    {
        try
        {
            var created = await _aircraftService.CreateAsync(dto, ct);
            return CreatedAtAction(nameof(GetById), new { id = created.AircraftId }, created);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to create aircraft: {Message}", ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Aircraft could not be created due to a duplicate registration or invalid airline reference." });
        }
    }

    [HttpPut("{id:int}")]
    [ProducesResponseType(typeof(AircraftResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<AircraftResponseDto>> Update(int id, [FromBody] UpdateAircraftDto dto, CancellationToken ct = default)
    {
        try
        {
            var updated = await _aircraftService.UpdateAsync(id, dto, ct);
            if (updated is null)
            {
                return NotFound(new { message = $"Aircraft with ID {id} not found." });
            }
            return Ok(updated);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to update aircraft {Id}: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Aircraft could not be updated due to a duplicate registration or invalid airline reference." });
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
            var deleted = await _aircraftService.DeleteAsync(id, ct);
            if (!deleted)
            {
                return NotFound(new { message = $"Aircraft with ID {id} not found." });
            }
            return NoContent();
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Cannot delete aircraft {Id}: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Aircraft cannot be deleted because it is currently assigned to existing flight records." });
        }
    }
}
