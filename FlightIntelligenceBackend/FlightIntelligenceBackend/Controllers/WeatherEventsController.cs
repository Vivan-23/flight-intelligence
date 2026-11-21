using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Controllers;

[ApiController]
[Route("api/weather-events")]
public class WeatherEventsController : ControllerBase
{
    private readonly IWeatherEventService _weatherService;
    private readonly ILogger<WeatherEventsController> _logger;

    public WeatherEventsController(IWeatherEventService weatherService, ILogger<WeatherEventsController> logger)
    {
        _weatherService = weatherService;
        _logger = logger;
    }

    [HttpGet]
    [ProducesResponseType(typeof(PagedResult<WeatherEventResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<WeatherEventResponseDto>>> GetAll(
        [FromQuery] DateTimeOffset? startTime = null,
        [FromQuery] DateTimeOffset? endTime = null,
        [FromQuery] short? minSeverity = null,
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _weatherService.GetAllAsync(startTime, endTime, minSeverity, page, pageSize, ct);
        return Ok(result);
    }

    [HttpGet("{id:long}")]
    [ProducesResponseType(typeof(WeatherEventResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<WeatherEventResponseDto>> GetById(long id, CancellationToken ct = default)
    {
        var result = await _weatherService.GetByIdAsync(id, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Weather event with ID {id} not found." });
        }
        return Ok(result);
    }

    [HttpPost]
    [ProducesResponseType(typeof(WeatherEventResponseDto), StatusCodes.Status201Created)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<WeatherEventResponseDto>> Create([FromBody] CreateWeatherEventDto dto, CancellationToken ct = default)
    {
        try
        {
            var created = await _weatherService.CreateAsync(dto, ct);
            return CreatedAtAction(nameof(GetById), new { id = created.WeatherEventId }, created);
        }
        catch (ArgumentException ex)
        {
            return BadRequest(new { message = ex.Message });
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to create weather event: {Message}", ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Weather event could not be created due to database constraint violation." });
        }
    }

    [HttpPut("{id:long}")]
    [ProducesResponseType(typeof(WeatherEventResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<WeatherEventResponseDto>> Update(long id, [FromBody] UpdateWeatherEventDto dto, CancellationToken ct = default)
    {
        try
        {
            var updated = await _weatherService.UpdateAsync(id, dto, ct);
            if (updated is null)
            {
                return NotFound(new { message = $"Weather event with ID {id} not found." });
            }
            return Ok(updated);
        }
        catch (ArgumentException ex)
        {
            return BadRequest(new { message = ex.Message });
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to update weather event {Id}: {Message}", id, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Weather event could not be updated due to database constraint violation." });
        }
    }

    [HttpDelete("{id:long}")]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> Delete(long id, CancellationToken ct = default)
    {
        var deleted = await _weatherService.DeleteAsync(id, ct);
        if (!deleted)
        {
            return NotFound(new { message = $"Weather event with ID {id} not found." });
        }
        return NoContent();
    }
}
