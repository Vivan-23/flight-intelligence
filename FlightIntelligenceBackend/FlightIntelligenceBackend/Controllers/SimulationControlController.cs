using System.Text;
using System.Text.Json;
using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Models;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;
using Npgsql;
using RabbitMQ.Client;

namespace FlightIntelligenceBackend.Controllers;

[ApiController]
[Route("api/simulation-control")]
public sealed class SimulationControlController : ControllerBase
{
    private readonly FlightIntelligenceDbContext _db;
    private readonly IServiceProvider _services;
    public SimulationControlController(FlightIntelligenceDbContext db, IServiceProvider services) { _db = db; _services = services; }

    public sealed record Heartbeat(Guid RunId, string QueueName, DateTimeOffset SimulationTime, string? FlightPrefix,
        int? TrafficMin = null, int? TrafficMax = null, int? Airborne = null);
    public sealed record FlightTimeChange(string FlightId, string Status, DateTimeOffset Departure, DateTimeOffset Arrival, int DelayMinutes);
    public sealed record FlightTimes(Guid RunId, List<FlightTimeChange> Changes);
    public const int MaxTrafficTarget = 900;
    public sealed record ControlRequest(string Kind, JsonElement Payload);
    public sealed record Result(Guid RunId, string Status, string? Message);

    [HttpPost("worker")]
    public async Task<IActionResult> Worker([FromBody] Heartbeat heartbeat, CancellationToken ct)
    {
        if (heartbeat.FlightPrefix?.Length > 12 || heartbeat.RunId == Guid.Empty || heartbeat.QueueName != $"simulation.commands.{heartbeat.RunId:N}" || heartbeat.SimulationTime == default) return BadRequest();
        var changed = await _db.Database.ExecuteSqlInterpolatedAsync($"""
            INSERT INTO simulation_control_worker(singleton,run_id,queue_name,simulation_time,heartbeat_at,flight_prefix,traffic_min,traffic_max,airborne)
            VALUES(true,{heartbeat.RunId},{heartbeat.QueueName},{heartbeat.SimulationTime.ToUniversalTime()},now(),{heartbeat.FlightPrefix ?? ""},{heartbeat.TrafficMin},{heartbeat.TrafficMax},{heartbeat.Airborne})
            ON CONFLICT(singleton) DO UPDATE SET run_id=EXCLUDED.run_id, queue_name=EXCLUDED.queue_name,
                simulation_time=EXCLUDED.simulation_time, heartbeat_at=now(), flight_prefix=EXCLUDED.flight_prefix,
                traffic_min=EXCLUDED.traffic_min, traffic_max=EXCLUDED.traffic_max, airborne=EXCLUDED.airborne
            WHERE simulation_control_worker.run_id=EXCLUDED.run_id OR simulation_control_worker.heartbeat_at < now() - interval '3 minutes'
            """, ct);
        if (changed != 1) return Conflict(new { message="Another control-enabled simulation currently owns the worker lease." });
        await _db.Database.ExecuteSqlInterpolatedAsync($"""
            INSERT INTO simulation_control_runs(run_id,flight_prefix,started_simulation)
            VALUES({heartbeat.RunId},{heartbeat.FlightPrefix ?? ""},{heartbeat.SimulationTime.ToUniversalTime()})
            ON CONFLICT(run_id) DO NOTHING
            """,ct);
        await _db.Database.ExecuteSqlInterpolatedAsync($"""
            UPDATE simulation_control_commands SET status='ABANDONED',result='Simulation run ended before command completed',updated_at=now()
            WHERE run_id <> {heartbeat.RunId} AND status IN ('PUBLISHING','QUEUED','PROCESSING')
            """,ct);
        return NoContent();
    }

    public sealed record WeeklyEvents(Guid RunId, JsonElement Events);
    [HttpPost("worker/weekly-events")]
    public async Task<IActionResult> SaveWeeklyEvents([FromBody] WeeklyEvents request, CancellationToken ct)
    {
        if (request.RunId == Guid.Empty || request.Events.ValueKind != JsonValueKind.Array || request.Events.GetArrayLength()>5000) return BadRequest();
        await using var conn=new NpgsqlConnection(_db.Database.GetConnectionString()); await conn.OpenAsync(ct);
        await using var lease=new NpgsqlCommand("SELECT EXISTS(SELECT 1 FROM simulation_control_worker WHERE run_id=@run)",conn);
        lease.Parameters.AddWithValue("run",request.RunId);
        if (!(bool)(await lease.ExecuteScalarAsync(ct))!) return Conflict(new { message="Simulation lease is not active." });
        await using var cmd=new NpgsqlCommand("INSERT INTO simulation_weekly_events(run_id,event_index,payload) SELECT @run, ordinal::int, value FROM jsonb_array_elements(@payload::jsonb) WITH ORDINALITY AS e(value,ordinal) WHERE EXISTS (SELECT 1 FROM simulation_control_worker WHERE run_id=@run) ON CONFLICT(run_id,event_index) DO NOTHING",conn);
        cmd.Parameters.AddWithValue("run",request.RunId);cmd.Parameters.AddWithValue("payload",request.Events.GetRawText());await cmd.ExecuteNonQueryAsync(ct);
        return NoContent();
    }

    [HttpGet("weekly-events")]
    public async Task<IActionResult> ListWeeklyEvents([FromQuery] int page = 1, [FromQuery] int pageSize = 50, CancellationToken ct = default)
    {
        page = Math.Clamp(page, 1, 10000); pageSize = Math.Clamp(pageSize, 1, 100);
        var events=new List<JsonElement>();
        await using var conn=new NpgsqlConnection(_db.Database.GetConnectionString());await conn.OpenAsync(ct);
        await using var count=new NpgsqlCommand("SELECT count(*) FROM simulation_weekly_events WHERE run_id=(SELECT run_id FROM simulation_control_worker WHERE singleton=true)",conn);
        var total=Convert.ToInt32(await count.ExecuteScalarAsync(ct));
        await using var cmd=new NpgsqlCommand("SELECT payload::text FROM simulation_weekly_events WHERE run_id=(SELECT run_id FROM simulation_control_worker WHERE singleton=true) ORDER BY event_index LIMIT @limit OFFSET @offset",conn);
        cmd.Parameters.AddWithValue("limit",pageSize);cmd.Parameters.AddWithValue("offset",(page-1)*pageSize);
        await using var reader=await cmd.ExecuteReaderAsync(ct);
        while(await reader.ReadAsync(ct)) events.Add(JsonSerializer.Deserialize<JsonElement>(reader.GetString(0)));
        return Ok(new { items=events, totalCount=total, page, pageSize, totalPages=(int)Math.Ceiling((double)total/pageSize) });
    }

    [HttpGet("airport-weather/{icao}")]
    public async Task<IActionResult> AirportWeather(string icao, CancellationToken ct)
    {
        icao=icao.Trim().ToUpperInvariant();
        if (icao.Length != 4 || !icao.All(char.IsLetter)) return BadRequest();
        var events=new List<JsonElement>(); var controls=new List<object>();
        await using var conn=new NpgsqlConnection(_db.Database.GetConnectionString()); await conn.OpenAsync(ct);
        await using (var cmd=new NpgsqlCommand("SELECT payload::text FROM simulation_weekly_events WHERE run_id=(SELECT run_id FROM simulation_control_worker WHERE singleton=true) AND payload->>'airport'=@airport AND payload->>'type'='WEATHER' ORDER BY event_index",conn))
        {
            cmd.Parameters.AddWithValue("airport",icao);
            await using var reader=await cmd.ExecuteReaderAsync(ct);
            while(await reader.ReadAsync(ct)) events.Add(JsonSerializer.Deserialize<JsonElement>(reader.GetString(0)));
        }
        await using (var cmd=new NpgsqlCommand("SELECT payload::text,result FROM simulation_control_commands WHERE run_id=(SELECT run_id FROM simulation_control_worker WHERE singleton=true) AND kind='airport_weather' AND status='APPLIED' AND upper(payload->>'airport')=@airport ORDER BY created_at DESC LIMIT 10",conn))
        {
            cmd.Parameters.AddWithValue("airport",icao);
            await using var reader=await cmd.ExecuteReaderAsync(ct);
            while(await reader.ReadAsync(ct)) controls.Add(new { payload=JsonSerializer.Deserialize<JsonElement>(reader.GetString(0)), message=reader.IsDBNull(1)?null:reader.GetString(1) });
        }
        return Ok(new { source="simulation", events, controls });
    }

    [HttpDelete("worker/{runId:guid}")]
    public async Task<IActionResult> Disconnect(Guid runId, CancellationToken ct)
    {
        await _db.Database.ExecuteSqlInterpolatedAsync($"DELETE FROM simulation_control_worker WHERE run_id={runId}",ct);
        return NoContent();
    }

    [HttpGet("status")]
    public async Task<IActionResult> Status(CancellationToken ct)
    {
        await using var conn = new NpgsqlConnection(_db.Database.GetConnectionString()); await conn.OpenAsync(ct);
        await using var cmd = new NpgsqlCommand("SELECT run_id,simulation_time,heartbeat_at,flight_prefix,traffic_min,traffic_max,airborne FROM simulation_control_worker WHERE singleton=true",conn);
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        if (!await reader.ReadAsync(ct)) return Ok(new { online = false });
        var heartbeat = reader.GetFieldValue<DateTime>(2);
        return Ok(new { online = DateTime.UtcNow - heartbeat < TimeSpan.FromMinutes(3), runId = reader.GetGuid(0), simulationTime = reader.GetFieldValue<DateTime>(1), heartbeatAt = heartbeat, flightPrefix = reader.GetString(3),
            trafficMin = reader.IsDBNull(4) ? (int?)null : reader.GetInt32(4),
            trafficMax = reader.IsDBNull(5) ? (int?)null : reader.GetInt32(5),
            airborne = reader.IsDBNull(6) ? (int?)null : reader.GetInt32(6) });
    }

    [HttpGet("commands")]
    public async Task<IActionResult> List(CancellationToken ct)
    {
        var results = new List<object>();
        await using var conn = new NpgsqlConnection(_db.Database.GetConnectionString()); await conn.OpenAsync(ct);
        await using var cmd = new NpgsqlCommand("SELECT id,run_id,kind,status,result,created_at FROM simulation_control_commands ORDER BY created_at DESC LIMIT 30",conn);
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        while (await reader.ReadAsync(ct)) results.Add(new { id=reader.GetGuid(0), runId=reader.GetGuid(1), kind=reader.GetString(2), status=reader.GetString(3), message=reader.IsDBNull(4)?null:reader.GetString(4), createdAt=reader.GetFieldValue<DateTime>(5) });
        return Ok(results);
    }

    /// <summary>Persist worker-made timing changes (traffic ground holds) for the current run.</summary>
    [HttpPost("worker/flight-times")]
    public async Task<IActionResult> WorkerFlightTimes([FromBody] FlightTimes request, CancellationToken ct)
    {
        if (request.RunId == Guid.Empty || request.Changes is null || request.Changes.Count is 0 or > 500) return BadRequest();
        await using (var lease = new NpgsqlCommand("SELECT flight_prefix FROM simulation_control_worker WHERE singleton=true AND run_id=@run", new NpgsqlConnection(_db.Database.GetConnectionString())))
        {
            await lease.Connection!.OpenAsync(ct);
            lease.Parameters.AddWithValue("run", request.RunId);
            var prefix = await lease.ExecuteScalarAsync(ct) as string;
            await lease.Connection.CloseAsync();
            if (prefix is null) return Conflict(new { message="Run does not own the worker lease." });
            if (prefix.Length > 0 && request.Changes.Any(c => !c.FlightId.StartsWith(prefix + "-"))) return BadRequest(new { message="Change outside the current run." });
        }
        var ids = request.Changes.Select(c => c.FlightId).Distinct().ToList();
        var flights = await _db.Flights.Where(f => ids.Contains(f.FlightId)).ToDictionaryAsync(f => f.FlightId, ct);
        foreach (var change in request.Changes)
        {
            if (!flights.TryGetValue(change.FlightId, out var flight)) continue;
            flight.Status = change.Status;
            flight.ActualDepartureUtc = change.Departure.ToUniversalTime();
            flight.ActualArrivalUtc = change.Arrival.ToUniversalTime();
            flight.DelayMinutes = change.DelayMinutes;
        }
        await _db.SaveChangesAsync(ct);
        return NoContent();
    }

    [HttpPost("commands")]
    public async Task<IActionResult> Submit([FromBody] ControlRequest request, CancellationToken ct)
    {
        if (request.Kind is not ("add_flight" or "delay_flight" or "cancel_flight" or "airport_weather" or "set_traffic_range") || request.Payload.ValueKind != JsonValueKind.Object) return BadRequest(new { message="Unsupported command or invalid payload." });
        if (request.Kind == "set_traffic_range")
        {
            var p = request.Payload;
            bool enabled = !p.TryGetProperty("enabled", out var e) || e.ValueKind != JsonValueKind.False;
            if (enabled && (!p.TryGetProperty("min", out var lo) || !lo.TryGetInt32(out var min) ||
                            !p.TryGetProperty("max", out var hi) || !hi.TryGetInt32(out var max) ||
                            min < 0 || max < 1 || min > max || max > MaxTrafficTarget))
                return BadRequest(new { message=$"Airborne range must satisfy 0 <= min <= max <= {MaxTrafficTarget}." });
        }
        var factory = _services.GetService<ConnectionFactory>();
        if (factory is null) return StatusCode(503,new { message="Command broker unavailable." });
        await using var conn = new NpgsqlConnection(_db.Database.GetConnectionString()); await conn.OpenAsync(ct);
        Guid runId; string queue;
        await using (var worker = new NpgsqlCommand("SELECT run_id,queue_name FROM simulation_control_worker WHERE singleton=true AND heartbeat_at > now() - interval '3 minutes'",conn))
        await using (var reader = await worker.ExecuteReaderAsync(ct))
        { if (!await reader.ReadAsync(ct)) return StatusCode(503,new { message="No control-enabled simulation is currently connected." }); runId=reader.GetGuid(0); queue=reader.GetString(1); }
        var id=Guid.NewGuid(); string payload=request.Payload.GetRawText();
        await using (var insert = new NpgsqlCommand("INSERT INTO simulation_control_commands(id,run_id,kind,payload,status) VALUES(@id,@run,@kind,@payload::jsonb,'PUBLISHING')",conn))
        { insert.Parameters.AddWithValue("id",id);insert.Parameters.AddWithValue("run",runId);insert.Parameters.AddWithValue("kind",request.Kind);insert.Parameters.AddWithValue("payload",payload);await insert.ExecuteNonQueryAsync(ct); }
        try
        {
            using var connection=factory.CreateConnection(); using var channel=connection.CreateModel(); channel.ConfirmSelect();
            var props=channel.CreateBasicProperties(); props.Persistent=true; props.MessageId=id.ToString(); props.ContentType="application/json";
            var body=JsonSerializer.SerializeToUtf8Bytes(new { id, runId, kind=request.Kind, payload=request.Payload });
            var returned = false;
            channel.BasicReturn += (_, _) => returned = true;
            channel.BasicPublish("",queue,true,props,body); channel.WaitForConfirmsOrDie(TimeSpan.FromSeconds(5));
            if (returned) throw new InvalidOperationException("Command queue is unavailable.");
            await using var update=new NpgsqlCommand("UPDATE simulation_control_commands SET status='QUEUED',updated_at=now() WHERE id=@id AND status='PUBLISHING'",conn); update.Parameters.AddWithValue("id",id); await update.ExecuteNonQueryAsync(ct);
            return Accepted(new { id, runId, status="QUEUED" });
        }
        catch (Exception)
        {
            await using var update=new NpgsqlCommand("UPDATE simulation_control_commands SET result='Delivery uncertain; do not retry until checked',updated_at=now() WHERE id=@id AND status='PUBLISHING'",conn);update.Parameters.AddWithValue("id",id);await update.ExecuteNonQueryAsync(ct);
            return StatusCode(503,new { message="Delivery is uncertain. Check the command list before retrying.", id });
        }
    }

    [HttpPut("commands/{id:guid}/claim/{runId:guid}")]
    public async Task<IActionResult> Claim(Guid id, Guid runId, CancellationToken ct)
    {
        await using var conn=new NpgsqlConnection(_db.Database.GetConnectionString());await conn.OpenAsync(ct);
        await using var cmd=new NpgsqlCommand("UPDATE simulation_control_commands SET status='PROCESSING',updated_at=now() WHERE id=@id AND run_id=@run AND status IN ('PUBLISHING','QUEUED','PROCESSING') AND EXISTS (SELECT 1 FROM simulation_control_worker WHERE singleton=true AND run_id=@run AND heartbeat_at>now()-interval '3 minutes')",conn);
        cmd.Parameters.AddWithValue("id",id);cmd.Parameters.AddWithValue("run",runId);
        return await cmd.ExecuteNonQueryAsync(ct)==1 ? NoContent() : Conflict(new { message="Command is resolved or its simulation lease has expired." });
    }

    // An APPLIED command can be redelivered if the worker failed after the
    // transaction committed but before it updated its in-memory schedule.
    [HttpGet("commands/{id:guid}/applied/{runId:guid}")]
    public async Task<IActionResult> AppliedCommand(Guid id, Guid runId, CancellationToken ct)
    {
        await using var conn=new NpgsqlConnection(_db.Database.GetConnectionString()); await conn.OpenAsync(ct);
        await using (var check=new NpgsqlCommand("SELECT kind FROM simulation_control_commands WHERE id=@id AND run_id=@run AND status='APPLIED' AND EXISTS (SELECT 1 FROM simulation_control_worker WHERE singleton=true AND run_id=@run AND heartbeat_at>now()-interval '3 minutes')",conn))
        {
            check.Parameters.AddWithValue("id",id);check.Parameters.AddWithValue("run",runId);
            var kind=await check.ExecuteScalarAsync(ct);
            if(kind is not string name || name is not ("delay_flight" or "cancel_flight" or "airport_weather" or "add_flight")) return Conflict();
        }
        var changes=new List<FlightChange>();
        await using var cmd=new NpgsqlCommand("SELECT f.flight_id,f.status,f.actual_departure_utc,f.actual_arrival_utc,f.delay_minutes FROM flights f WHERE EXISTS (SELECT 1 FROM flight_events e WHERE e.flight_id=f.flight_id AND e.metadata_json->>'commandId'=@id)",conn);
        cmd.Parameters.AddWithValue("id",id.ToString());
        await using var reader=await cmd.ExecuteReaderAsync(ct);
        while(await reader.ReadAsync(ct)) changes.Add(new FlightChange(reader.GetString(0),reader.GetString(1),reader.GetFieldValue<DateTime>(2),reader.GetFieldValue<DateTime>(3),reader.GetInt32(4)));
        return Ok(new {changes});
    }

    public sealed record FlightChange(string FlightId, string Status, DateTimeOffset Departure, DateTimeOffset Arrival, int DelayMinutes);
    public sealed record ApplyChanges(Guid RunId, DateTimeOffset SimulationTime, string Description, List<FlightChange> Changes);

    [HttpPut("commands/{id:guid}/apply-changes")]
    public async Task<IActionResult> ApplyFlightChanges(Guid id, [FromBody] ApplyChanges request, CancellationToken ct)
    {
        if (request.RunId == Guid.Empty || request.SimulationTime == default || request.Changes is null || request.Changes.Count > 500 || request.Description?.Length > 300 || request.Changes.Select(x => x.FlightId).Distinct().Count() != request.Changes.Count) return BadRequest();
        await using var transaction = await _db.Database.BeginTransactionAsync(ct);
        var conn = (NpgsqlConnection)_db.Database.GetDbConnection();
        await using var check = new NpgsqlCommand("SELECT status,kind FROM simulation_control_commands WHERE id=@id AND run_id=@run FOR UPDATE",conn,(NpgsqlTransaction)_db.Database.CurrentTransaction!.GetDbTransaction());
        check.Parameters.AddWithValue("id",id); check.Parameters.AddWithValue("run",request.RunId);
        string status; string kind;
        await using (var reader=await check.ExecuteReaderAsync(ct))
        { if (!await reader.ReadAsync(ct)) return NotFound(); status=reader.GetString(0);kind=reader.GetString(1); }
        if (status == "APPLIED") return NoContent();
        if (status is not ("QUEUED" or "PUBLISHING" or "PROCESSING") || kind is not ("delay_flight" or "cancel_flight" or "airport_weather")) return Conflict();
        foreach (var change in request.Changes)
        {
            if (change.Status is not ("SCHEDULED" or "EXTRA" or "CANCELLED") || change.DelayMinutes is < 0 or > 1440 || change.Arrival <= change.Departure) return BadRequest();
            var flight=await _db.Flights.SingleOrDefaultAsync(f => f.FlightId==change.FlightId,ct);
            if (flight is null) return NotFound(new { message=$"Flight {change.FlightId} was not found." });
            flight.Status=change.Status; flight.ActualDepartureUtc=change.Departure.ToUniversalTime(); flight.ActualArrivalUtc=change.Arrival.ToUniversalTime(); flight.DelayMinutes=change.DelayMinutes;
            _db.FlightEvents.Add(new FlightEvent { FlightId=change.FlightId, EventType=kind.ToUpperInvariant(), TimestampUtc=request.SimulationTime.ToUniversalTime(), Description=request.Description, MetadataJson=JsonSerializer.Serialize(new { commandId=id, simulatedDeparture=change.Departure, simulatedArrival=change.Arrival }) });
        }
        await _db.SaveChangesAsync(ct);
        await using var finish=new NpgsqlCommand("UPDATE simulation_control_commands SET status='APPLIED',result=@result,updated_at=now() WHERE id=@id AND run_id=@run",conn,(NpgsqlTransaction)_db.Database.CurrentTransaction!.GetDbTransaction());
        finish.Parameters.AddWithValue("id",id);finish.Parameters.AddWithValue("run",request.RunId);finish.Parameters.AddWithValue("result",request.Description ?? "Applied");await finish.ExecuteNonQueryAsync(ct);
        await transaction.CommitAsync(ct);
        return NoContent();
    }

    [HttpPut("commands/{id:guid}/result")]
    public async Task<IActionResult> Complete(Guid id, [FromBody] Result result, CancellationToken ct)
    {
        if (result.RunId == Guid.Empty || result.Status is not ("APPLIED" or "REJECTED" or "FAILED") || result.Message?.Length > 500) return BadRequest();
        await using var conn=new NpgsqlConnection(_db.Database.GetConnectionString());await conn.OpenAsync(ct);
        await using var cmd=new NpgsqlCommand("UPDATE simulation_control_commands SET status=@status,result=@result,updated_at=now() WHERE id=@id AND run_id=@run AND status IN ('QUEUED','PUBLISHING','PROCESSING') AND EXISTS (SELECT 1 FROM simulation_control_worker WHERE singleton=true AND run_id=@run AND heartbeat_at>now()-interval '3 minutes')",conn);
        cmd.Parameters.AddWithValue("status",result.Status);cmd.Parameters.AddWithValue("result",(object?)result.Message ?? DBNull.Value);cmd.Parameters.AddWithValue("id",id);cmd.Parameters.AddWithValue("run",result.RunId);
        return await cmd.ExecuteNonQueryAsync(ct)==1 ? NoContent() : Conflict(new { message="Command is already resolved or belongs to another run." });
    }
}
