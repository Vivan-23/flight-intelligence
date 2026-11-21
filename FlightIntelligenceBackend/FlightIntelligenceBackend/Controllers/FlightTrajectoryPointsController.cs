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

    // Run identity is derived from stored flight IDs so even pre-control runs
    // remain discoverable without registering them retroactively.
    [HttpGet("history/runs")]
    public async Task<IActionResult> HistoryRuns([FromServices] FlightIntelligenceBackend.Data.FlightIntelligenceDbContext db, CancellationToken ct)
    {
        await using var conn=new Npgsql.NpgsqlConnection(db.Database.GetConnectionString());
        await conn.OpenAsync(ct);
        await using var cmd=new Npgsql.NpgsqlCommand("SELECT split_part(flight_id,'-',1), min(timestamp_utc), max(timestamp_utc) FROM flight_trajectory_points GROUP BY 1 ORDER BY 2 DESC",conn);
        await using var reader=await cmd.ExecuteReaderAsync(ct);
        var runs=new List<object>();
        while(await reader.ReadAsync(ct)) runs.Add(new { prefix=reader.GetString(0), first=reader.GetDateTime(1), last=reader.GetDateTime(2) });
        return Ok(runs);
    }

    [HttpGet("history/range")]
    public async Task<IActionResult> GetHistoryRange(
        [FromQuery] string? runPrefix,
        [FromServices] FlightIntelligenceBackend.Data.FlightIntelligenceDbContext db,
        CancellationToken ct)
    {
        var points = db.FlightTrajectoryPoints.AsNoTracking();
        if (!string.IsNullOrWhiteSpace(runPrefix)) points = points.Where(p => p.FlightId.StartsWith(runPrefix + "-"));
        var first = await points.MinAsync(p => (DateTimeOffset?)p.TimestampUtc, ct);
        var last = await points.MaxAsync(p => (DateTimeOffset?)p.TimestampUtc, ct);
        return Ok(new { first, last });
    }

    [HttpGet("history/snapshot")]
    public async Task<IActionResult> GetHistorySnapshot(
        [FromQuery] DateTimeOffset at,
        [FromQuery] string? runPrefix,
        [FromServices] FlightIntelligenceBackend.Data.FlightIntelligenceDbContext db,
        CancellationToken ct)
    {
        if (at == default) return BadRequest(new { message = "A valid UTC time is required." });
        var end = at.ToUniversalTime();
        var start = end.AddSeconds(-20);
        // Return only the newest recorded observation per flight in this window.
        var records = await db.FlightTrajectoryPoints.FromSqlInterpolated($"""
            SELECT DISTINCT ON (flight_id) * FROM flight_trajectory_points
            WHERE timestamp_utc >= {start} AND timestamp_utc <= {end}
            ORDER BY flight_id, timestamp_utc DESC
            """).AsNoTracking().Where(p => runPrefix == null || p.FlightId.StartsWith(runPrefix + "-")).Take(2001).Select(p => new {
                p.FlightId, p.TimestampUtc, p.Latitude, p.Longitude, p.AltitudeFt,
                p.GroundSpeedKt, p.VerticalRateFpm, p.TrackDeg,
                p.AccelerationKtPerSec, p.TurnRateDegPerSec, p.Phase
            }).ToListAsync(ct);
        if (records.Count > 2000) return StatusCode(413, new { message = "Too many flights in this snapshot; server-side paging is required." });
        return Ok(new { at = end, lookbackSeconds = 20, flights = records });
    }

    [HttpGet("flight/{flightId}/recovery-window")]
    public async Task<IActionResult> GetRecoveryWindow(string flightId, [FromQuery] DateTimeOffset at,
        [FromServices] FlightIntelligenceBackend.Data.FlightIntelligenceDbContext db, CancellationToken ct)
    {
        if (at == default) return BadRequest();
        var points=await db.FlightTrajectoryPoints.AsNoTracking()
            .Where(p=>p.FlightId==flightId && p.TimestampUtc<=at.ToUniversalTime())
            .OrderByDescending(p=>p.TimestampUtc).Take(30)
            .Select(p=>new {p.TimestampUtc,p.Latitude,p.Longitude,p.AltitudeFt,p.GroundSpeedKt,
                p.VerticalRateFpm,p.TrackDeg,p.AccelerationKtPerSec,p.TurnRateDegPerSec,p.Phase})
            .ToListAsync(ct);
        points.Reverse();return Ok(points);
    }

    // A recovered simulator must never leave observations that were produced
    // after its checkpoint. Those points would otherwise win the "latest"
    // query in the map and make an aircraft appear to jump into the future.
    [HttpPost("recovery/trim-after")]
    public async Task<IActionResult> TrimAfterRecoveryCheckpoint(
        [FromQuery] DateTimeOffset at,
        [FromQuery] string? runPrefix,
        [FromServices] FlightIntelligenceBackend.Data.FlightIntelligenceDbContext db,
        CancellationToken ct)
    {
        if (at == default)
            return BadRequest(new { message = "A valid UTC checkpoint time is required." });
        // Recovery must only rewind the run that is being restored. Without a
        // prefix, a restore would delete newer telemetry from unrelated runs.
        if (string.IsNullOrWhiteSpace(runPrefix))
            return BadRequest(new { message = "runPrefix is required so recovery cannot trim other runs." });
        var flightPrefix = runPrefix.Trim() + "-";

        var cutoff = at.ToUniversalTime();
        await using var transaction = await db.Database.BeginTransactionAsync(ct);

        var statesRewound = await db.Database.ExecuteSqlInterpolatedAsync($"""
            WITH affected AS (
                SELECT DISTINCT flight_id FROM flight_trajectory_points
                WHERE timestamp_utc > {cutoff} AND starts_with(flight_id, {flightPrefix})
            ), latest_valid AS (
                SELECT DISTINCT ON (p.flight_id) p.*
                FROM flight_trajectory_points p
                JOIN affected a ON a.flight_id = p.flight_id
                WHERE p.timestamp_utc <= {cutoff}
                ORDER BY p.flight_id, p.timestamp_utc DESC
            )
            UPDATE flight_states s SET
                timestamp_utc = p.timestamp_utc,
                latitude = p.latitude, longitude = p.longitude,
                altitude_ft = p.altitude_ft, ground_speed_kt = p.ground_speed_kt,
                vertical_rate_fpm = p.vertical_rate_fpm, track_deg = p.track_deg,
                acceleration_kt_per_sec = p.acceleration_kt_per_sec,
                turn_rate_deg_per_sec = p.turn_rate_deg_per_sec, phase = p.phase
            FROM latest_valid p
            WHERE s.flight_id = p.flight_id
            """, ct);

        var statesRemoved = await db.Database.ExecuteSqlInterpolatedAsync($"""
            DELETE FROM flight_states s
            WHERE starts_with(s.flight_id, {flightPrefix})
            AND EXISTS (
                SELECT 1 FROM flight_trajectory_points future
                WHERE future.flight_id = s.flight_id AND future.timestamp_utc > {cutoff}
            )
            AND NOT EXISTS (
                SELECT 1 FROM flight_trajectory_points valid
                WHERE valid.flight_id = s.flight_id AND valid.timestamp_utc <= {cutoff}
            )
            """, ct);

        var pointsRemoved = await db.FlightTrajectoryPoints
            .Where(p => p.TimestampUtc > cutoff && p.FlightId.StartsWith(flightPrefix))
            .ExecuteDeleteAsync(ct);

        // Forget the trimmed events too; otherwise the inbox would discard the
        // replayed ticks (same deterministic event IDs) and leave a history gap.
        var inboxForgotten = await db.QueueInboxMessages
            .Where(m => m.FlightId != null && m.FlightId.StartsWith(flightPrefix) && m.TimestampUtc > cutoff)
            .ExecuteDeleteAsync(ct);

        await transaction.CommitAsync(ct);
        _logger.LogInformation(
            "Trimmed {PointsRemoved} future trajectory points after recovery checkpoint {Checkpoint}; rewound {StatesRewound} states",
            pointsRemoved, cutoff, statesRewound);
        return Ok(new { checkpointUtc = cutoff, runPrefix = runPrefix.Trim(), pointsRemoved, statesRewound, statesRemoved, inboxForgotten });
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
