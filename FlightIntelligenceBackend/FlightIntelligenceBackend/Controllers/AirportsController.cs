using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Controllers;

[ApiController]
[Route("api/airports")]
public class AirportsController : ControllerBase
{
    private readonly IAirportService _airportService;
    private readonly ILogger<AirportsController> _logger;

    public AirportsController(IAirportService airportService, ILogger<AirportsController> logger)
    {
        _airportService = airportService;
        _logger = logger;
    }

    [HttpGet]
    [ProducesResponseType(typeof(PagedResult<AirportResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<AirportResponseDto>>> GetAll(
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _airportService.GetAllAsync(page, pageSize, ct);
        return Ok(result);
    }

    [HttpGet("{id:int}")]
    [ProducesResponseType(typeof(AirportResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<AirportResponseDto>> GetById(int id, CancellationToken ct = default)
    {
        var result = await _airportService.GetByIdAsync(id, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Airport with ID {id} not found." });
        }
        return Ok(result);
    }

    [HttpGet("by-icao/{icaoCode}")]
    [ProducesResponseType(typeof(AirportResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<AirportResponseDto>> GetByIcao(string icaoCode, CancellationToken ct = default)
    {
        var result = await _airportService.GetByIcaoAsync(icaoCode, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Airport with ICAO '{icaoCode}' not found." });
        }
        return Ok(result);
    }

    [HttpPost]
    [ProducesResponseType(typeof(AirportResponseDto), StatusCodes.Status201Created)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<AirportResponseDto>> Create([FromBody] CreateAirportDto dto, CancellationToken ct = default)
    {
        try
        {
            var created = await _airportService.CreateAsync(dto, ct);
            return CreatedAtAction(nameof(GetById), new { id = created.AirportId }, created);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to create airport due to database constraint: {Message}", ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Airport could not be created because of a duplicate code or constraint violation." });
        }
    }

    [HttpPut("{id:int}")]
    [ProducesResponseType(typeof(AirportResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<AirportResponseDto>> Update(int id, [FromBody] UpdateAirportDto dto, CancellationToken ct = default)
    {
        try
        {
            var updated = await _airportService.UpdateAsync(id, dto, ct);
            if (updated is null)
            {
                return NotFound(new { message = $"Airport with ID {id} not found." });
            }
            return Ok(updated);
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to update airport {Id}: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Airport could not be updated because of a duplicate code or constraint violation." });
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
            var deleted = await _airportService.DeleteAsync(id, ct);
            if (!deleted)
            {
                return NotFound(new { message = $"Airport with ID {id} not found." });
            }
            return NoContent();
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Cannot delete airport {Id} because it is referenced: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Airport cannot be deleted because it is referenced by existing routes or flights." });
        }
    }
}
