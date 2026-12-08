using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Controllers;

[ApiController]
[Route("api/flights")]
public class FlightsController : ControllerBase
{
    private readonly IFlightService _flightService;
    private readonly ILogger<FlightsController> _logger;

    public FlightsController(IFlightService flightService, ILogger<FlightsController> logger)
    {
        _flightService = flightService;
        _logger = logger;
    }

    [HttpGet]
    [ProducesResponseType(typeof(PagedResult<FlightResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<FlightResponseDto>>> GetAll(
        [FromQuery] string? status = null,
        [FromQuery] int? originAirportId = null,
        [FromQuery] int? destinationAirportId = null,
        [FromQuery] string? flightNumber = null,
        [FromQuery] string? runPrefix = null,
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _flightService.GetAllAsync(status, originAirportId, destinationAirportId, flightNumber, page, pageSize, ct, runPrefix);
        return Ok(result);
    }

    /// <summary>Scheduled departures and arrivals for one airport and UTC day.</summary>
    [HttpGet("airport-schedule/{icao}")]
    public async Task<IActionResult> GetAirportSchedule(
        string icao, [FromQuery] DateOnly? date, [FromQuery] string? runPrefix,
        [FromServices] FlightIntelligenceBackend.Data.FlightIntelligenceDbContext db,
        CancellationToken ct = default)
    {
        icao = icao.Trim().ToUpperInvariant();
        if (icao.Length != 4 || !icao.All(char.IsLetter) || !date.HasValue)
            return BadRequest(new { message = "A valid ICAO code and UTC date are required." });

        var airportId = await db.Airports.AsNoTracking()
            .Where(a => a.IcaoCode == icao).Select(a => (int?)a.AirportId).FirstOrDefaultAsync(ct);
        if (!airportId.HasValue) return NotFound(new { message = "Airport not found." });

        var start = new DateTimeOffset(date.Value.ToDateTime(TimeOnly.MinValue), TimeSpan.Zero);
        var end = start.AddDays(1);
        var query = db.Flights.AsNoTracking()
            .Include(f => f.Airline).Include(f => f.Aircraft)
            .Include(f => f.OriginAirport).Include(f => f.DestinationAirport)
            .Where(f => (f.OriginAirportId == airportId && f.ScheduledDepartureUtc >= start && f.ScheduledDepartureUtc < end)
                     || (f.DestinationAirportId == airportId && f.ScheduledArrivalUtc >= start && f.ScheduledArrivalUtc < end));
        if (!string.IsNullOrWhiteSpace(runPrefix))
            query = query.Where(f => f.FlightId.StartsWith(runPrefix + "-"));
        var records = await query.ToListAsync(ct);
        return Ok(new {
            departures = records.Where(f => f.OriginAirportId == airportId && f.ScheduledDepartureUtc >= start && f.ScheduledDepartureUtc < end)
                .OrderBy(f => f.ScheduledDepartureUtc).Select(FlightService.MapToResponseDto),
            arrivals = records.Where(f => f.DestinationAirportId == airportId && f.ScheduledArrivalUtc >= start && f.ScheduledArrivalUtc < end)
                .OrderBy(f => f.ScheduledArrivalUtc).Select(FlightService.MapToResponseDto)
        });
    }

    [HttpGet("{flightId}")]
    [ProducesResponseType(typeof(FlightResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<FlightResponseDto>> GetById(string flightId, CancellationToken ct = default)
    {
        var result = await _flightService.GetByIdAsync(flightId, ct);
        if (result is null)
        {
            return NotFound(new { message = $"Flight with ID '{flightId}' not found." });
        }
        return Ok(result);
    }

    public sealed record FlightArrivalRequest(DateTimeOffset ArrivedAtUtc);

    /// <summary>
    /// Mark a simulated flight as arrived once the trajectory worker confirms
    /// physical destination capture. Idempotent: repeating it is harmless.
    /// </summary>
    [HttpPost("{flightId}/arrival")]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> MarkArrived(
        string flightId,
        [FromBody] FlightArrivalRequest request,
        [FromServices] FlightIntelligenceBackend.Data.FlightIntelligenceDbContext db,
        CancellationToken ct = default)
    {
        if (request.ArrivedAtUtc == default)
            return BadRequest(new { message = "arrivedAtUtc is required." });
        var flight = await db.Flights.FirstOrDefaultAsync(f => f.FlightId == flightId, ct);
        if (flight is null)
            return NotFound(new { message = $"Flight with ID '{flightId}' not found." });
        if (flight.Status == "CANCELLED")
            return BadRequest(new { message = "A cancelled flight cannot arrive." });

        flight.Status = "ARRIVED";
        flight.ActualArrivalUtc = request.ArrivedAtUtc.ToUniversalTime();
        await db.SaveChangesAsync(ct);
        _logger.LogInformation("Flight {FlightId} arrived at {ArrivedAt}", flightId, flight.ActualArrivalUtc);
        return Ok(new { flightId, status = flight.Status, actualArrivalUtc = flight.ActualArrivalUtc });
    }

    [HttpGet("by-status/{status}")]
    [ProducesResponseType(typeof(PagedResult<FlightResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<FlightResponseDto>>> GetByStatus(
        string status,
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _flightService.GetByStatusAsync(status, page, pageSize, ct);
        return Ok(result);
    }

    [HttpGet("departing/{airportId:int}")]
    [ProducesResponseType(typeof(PagedResult<FlightResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<FlightResponseDto>>> GetDeparting(
        int airportId,
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _flightService.GetDepartingFlightsAsync(airportId, page, pageSize, ct);
        return Ok(result);
    }

    [HttpGet("arriving/{airportId:int}")]
    [ProducesResponseType(typeof(PagedResult<FlightResponseDto>), StatusCodes.Status200OK)]
    public async Task<ActionResult<PagedResult<FlightResponseDto>>> GetArriving(
        int airportId,
        [FromQuery] int page = 1,
        [FromQuery] int pageSize = 50,
        CancellationToken ct = default)
    {
        var result = await _flightService.GetArrivingFlightsAsync(airportId, page, pageSize, ct);
        return Ok(result);
    }

    [HttpPost]
    [ProducesResponseType(typeof(FlightResponseDto), StatusCodes.Status201Created)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<FlightResponseDto>> Create([FromBody] CreateFlightDto dto, CancellationToken ct = default)
    {
        try
        {
            var created = await _flightService.CreateAsync(dto, ct);
            return CreatedAtAction(nameof(GetById), new { flightId = created.FlightId }, created);
        }
        catch (ArgumentException ex)
        {
            return BadRequest(new { message = ex.Message });
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to create flight {FlightId}: {Message}", dto.FlightId, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Flight could not be created due to a duplicate flight_id or invalid foreign key references." });
        }
    }

    [HttpPut("{flightId}")]
    [ProducesResponseType(typeof(FlightResponseDto), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<ActionResult<FlightResponseDto>> Update(string flightId, [FromBody] UpdateFlightDto dto, CancellationToken ct = default)
    {
        try
        {
            var updated = await _flightService.UpdateAsync(flightId, dto, ct);
            if (updated is null)
            {
                return NotFound(new { message = $"Flight with ID '{flightId}' not found." });
            }
            return Ok(updated);
        }
        catch (ArgumentException ex)
        {
            return BadRequest(new { message = ex.Message });
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Failed to update flight {FlightId}: {Message}", flightId, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Flight could not be updated due to database constraint or foreign key violation." });
        }
    }

    [HttpDelete("{flightId}")]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    [ProducesResponseType(StatusCodes.Status409Conflict)]
    public async Task<IActionResult> Delete(string flightId, CancellationToken ct = default)
    {
        try
        {
            var deleted = await _flightService.DeleteAsync(flightId, ct);
            if (!deleted)
            {
                return NotFound(new { message = $"Flight with ID '{flightId}' not found." });
            }
            return NoContent();
        }
        catch (DbUpdateException ex)
        {
            _logger.LogWarning("Cannot delete flight {FlightId}: {Message}", flightId, ex.InnerException?.Message ?? ex.Message);
            return Conflict(new { message = "Flight cannot be deleted because dependent records prevent deletion." });
        }
    }
}
