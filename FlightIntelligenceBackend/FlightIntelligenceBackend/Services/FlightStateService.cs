using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Services;

public interface IFlightStateService
{
    Task<PagedResult<FlightStateResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default, string? runPrefix = null);
    Task<LiveFlightSnapshotResponseDto> GetLiveSnapshotAsync(CancellationToken ct = default, string? runPrefix = null);
    Task<FlightStateResponseDto?> GetByFlightIdAsync(string flightId, CancellationToken ct = default);
    Task<FlightStateResponseDto> CreateOrUpdateAsync(CreateFlightStateDto dto, CancellationToken ct = default);
    Task<FlightStateResponseDto?> UpdateAsync(string flightId, UpdateFlightStateDto dto, CancellationToken ct = default);
    Task<bool> DeleteAsync(string flightId, CancellationToken ct = default);
}

public class FlightStateService : IFlightStateService
{
    private readonly FlightIntelligenceDbContext _db;

    public FlightStateService(FlightIntelligenceDbContext db)
    {
        _db = db;
    }

    public async Task<PagedResult<FlightStateResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default, string? runPrefix = null)
    {
        page = Math.Max(1, page);
        pageSize = Math.Clamp(pageSize, 1, 100);

        var query = _db.FlightStates.AsNoTracking();
        if (!string.IsNullOrWhiteSpace(runPrefix))
            query = query.Where(state => state.FlightId.StartsWith(runPrefix + "-"));
        var totalCount = await query.CountAsync(ct);

        var items = await query
            .OrderByDescending(s => s.TimestampUtc)
            .Skip((page - 1) * pageSize)
            .Take(pageSize)
            .Select(s => MapToResponseDto(s))
            .ToListAsync(ct);

        return new PagedResult<FlightStateResponseDto>
        {
            Items = items,
            TotalCount = totalCount,
            Page = page,
            PageSize = pageSize
        };
    }

    public async Task<LiveFlightSnapshotResponseDto> GetLiveSnapshotAsync(CancellationToken ct = default, string? runPrefix = null)
    {
        // Simulation timestamps, not wall-clock time, define what is live. This
        // keeps the endpoint correct when the simulator runs faster than real time.
        var stateQuery = _db.FlightStates.AsNoTracking();
        if (!string.IsNullOrWhiteSpace(runPrefix))
            stateQuery = stateQuery.Where(state => state.FlightId.StartsWith(runPrefix + "-"));

        var asOfUtc = await stateQuery.MaxAsync(state => (DateTimeOffset?)state.TimestampUtc, ct);
        if (!asOfUtc.HasValue)
            return new LiveFlightSnapshotResponseDto();

        var cutoffUtc = asOfUtc.Value.AddMinutes(-2);
        var entries = await stateQuery
            .Include(state => state.Flight).ThenInclude(flight => flight.Airline)
            .Include(state => state.Flight).ThenInclude(flight => flight.Aircraft)
            .Include(state => state.Flight).ThenInclude(flight => flight.OriginAirport)
            .Include(state => state.Flight).ThenInclude(flight => flight.DestinationAirport)
            .Where(state => state.TimestampUtc >= cutoffUtc)
            .Where(state => state.Flight.Status != "ARRIVED" && state.Flight.Status != "CANCELLED")
            .OrderByDescending(state => state.TimestampUtc)
            .ToListAsync(ct);

        return new LiveFlightSnapshotResponseDto
        {
            AsOfUtc = asOfUtc,
            Flights = entries.Select(state => FlightService.MapToResponseDto(state.Flight)).ToList(),
            States = entries.Select(MapToResponseDto).ToList()
        };
    }

    public async Task<FlightStateResponseDto?> GetByFlightIdAsync(string flightId, CancellationToken ct = default)
    {
        var state = await _db.FlightStates.AsNoTracking()
            .FirstOrDefaultAsync(s => s.FlightId == flightId, ct);

        return state is null ? null : MapToResponseDto(state);
    }

    public async Task<FlightStateResponseDto> CreateOrUpdateAsync(CreateFlightStateDto dto, CancellationToken ct = default)
    {
        var flightId = dto.FlightId.Trim();
        var existing = await _db.FlightStates.FirstOrDefaultAsync(s => s.FlightId == flightId, ct);

        if (existing is not null)
        {
            existing.TimestampUtc = dto.TimestampUtc;
            existing.Latitude = dto.Latitude;
            existing.Longitude = dto.Longitude;
            existing.AltitudeFt = dto.AltitudeFt;
            existing.GroundSpeedKt = dto.GroundSpeedKt;
            existing.VerticalRateFpm = dto.VerticalRateFpm;
            existing.TrackDeg = dto.TrackDeg;
            existing.AccelerationKtPerSec = dto.AccelerationKtPerSec;
            existing.TurnRateDegPerSec = dto.TurnRateDegPerSec;
            existing.Phase = dto.Phase.Trim().ToUpperInvariant();

            await _db.SaveChangesAsync(ct);
            return MapToResponseDto(existing);
        }

        var entity = new FlightState
        {
            FlightId = flightId,
            TimestampUtc = dto.TimestampUtc,
            Latitude = dto.Latitude,
            Longitude = dto.Longitude,
            AltitudeFt = dto.AltitudeFt,
            GroundSpeedKt = dto.GroundSpeedKt,
            VerticalRateFpm = dto.VerticalRateFpm,
            TrackDeg = dto.TrackDeg,
            AccelerationKtPerSec = dto.AccelerationKtPerSec,
            TurnRateDegPerSec = dto.TurnRateDegPerSec,
            Phase = dto.Phase.Trim().ToUpperInvariant()
        };

        _db.FlightStates.Add(entity);
        await _db.SaveChangesAsync(ct);

        return MapToResponseDto(entity);
    }

    public async Task<FlightStateResponseDto?> UpdateAsync(string flightId, UpdateFlightStateDto dto, CancellationToken ct = default)
    {
        var existing = await _db.FlightStates.FirstOrDefaultAsync(s => s.FlightId == flightId, ct);
        if (existing is null)
        {
            return null;
        }

        existing.TimestampUtc = dto.TimestampUtc;
        existing.Latitude = dto.Latitude;
        existing.Longitude = dto.Longitude;
        existing.AltitudeFt = dto.AltitudeFt;
        existing.GroundSpeedKt = dto.GroundSpeedKt;
        existing.VerticalRateFpm = dto.VerticalRateFpm;
        existing.TrackDeg = dto.TrackDeg;
        existing.AccelerationKtPerSec = dto.AccelerationKtPerSec;
        existing.TurnRateDegPerSec = dto.TurnRateDegPerSec;
        existing.Phase = dto.Phase.Trim().ToUpperInvariant();

        await _db.SaveChangesAsync(ct);
        return MapToResponseDto(existing);
    }

    public async Task<bool> DeleteAsync(string flightId, CancellationToken ct = default)
    {
        var entity = await _db.FlightStates.FirstOrDefaultAsync(s => s.FlightId == flightId, ct);
        if (entity is null)
        {
            return false;
        }

        _db.FlightStates.Remove(entity);
        await _db.SaveChangesAsync(ct);
        return true;
    }

    private static FlightStateResponseDto MapToResponseDto(FlightState s) => new()
    {
        FlightId = s.FlightId,
        TimestampUtc = s.TimestampUtc,
        Latitude = s.Latitude,
        Longitude = s.Longitude,
        AltitudeFt = s.AltitudeFt,
        GroundSpeedKt = s.GroundSpeedKt,
        VerticalRateFpm = s.VerticalRateFpm,
        TrackDeg = s.TrackDeg,
        AccelerationKtPerSec = s.AccelerationKtPerSec,
        TurnRateDegPerSec = s.TurnRateDegPerSec,
        Phase = s.Phase
    };
}
