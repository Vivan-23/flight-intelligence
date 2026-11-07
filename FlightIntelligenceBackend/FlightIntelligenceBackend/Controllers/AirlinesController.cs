using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Controllers;

[ApiController]
[Route("api/airlines")]
public class AirlinesController : ControllerBase
{
    private readonly IAirlineService _airlineService;
    private readonly ILogger<AirlinesController> _logger;

    public AirlinesController(IAirlineService airlineService, ILogger<AirlinesController> logger)
    {
        _airlineService = airlineService;
        _logger = logger;
    }

    [HttpGet]
    [ProducesResponseType(typeof(PagedResult<AirlineResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<AirlineResponseDto>>> GetAll(
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _airlineService.GetAllAsync(page, pageSize, ct);
        return Ok(result);
    }

    [HttpGet("{id:int}")]
    [ProducesResponseType(typeof(AirlineResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<AirlineResponseDto>> GetById(int id, CancellationToken ct = default)
    {
        var result = await _airlineService.GetByIdAsync(id, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Airline with ID {id} not found." });
        }
        return Ok(result);
    }

    [HttpPost]
    [ProducesResponseType(typeof(AirlineResponseDto), StatusCodes.Status201Created)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<AirlineResponseDto>> Create([FromBody] CreateAirlineDto dto, CancellationToken ct = default)
    {
        try
        {
            var created = await _airlineService.CreateAsync(dto, ct);
            return CreatedAtAction(nameof(GetById), new { id = created.AirlineId }, created);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to create airline due to database constraint: {Message}", ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Airline could not be created because of a duplicate code or constraint violation." });
        }
    }

    [HttpPut("{id:int}")]
    [ProducesResponseType(typeof(AirlineResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<AirlineResponseDto>> Update(int id, [FromBody] UpdateAirlineDto dto, CancellationToken ct = default)
    {
        try
        {
            var updated = await _airlineService.UpdateAsync(id, dto, ct);
            if (updated is null)
            {
                return NotFound(new { message = $"Airline with ID {id} not found." });
            }
            return Ok(updated);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to update airline {Id}: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Airline could not be updated because of a duplicate code or constraint violation." });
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
            var deleted = await _airlineService.DeleteAsync(id, ct);
            if (!deleted)
            {
                return NotFound(new { message = $"Airline with ID {id} not found." });
            }
            return NoContent();
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Cannot delete airline {Id} because it is referenced: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Airline cannot be deleted because it is referenced by existing aircraft, schedules, or flights." });
        }
    }
}
