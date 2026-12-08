using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Services;

public interface IFlightTrajectoryPointService
{
    Task<PagedResult<FlightTrajectoryPointResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default);
    Task<IReadOnlyList<FlightTrajectoryPointResponseDto>> GetByFlightIdAsync(string flightId, int limit = 500, CancellationToken ct = default);
    Task<FlightTrajectoryPointResponseDto?> GetByIdAsync(long id, CancellationToken ct = default);
    Task<FlightTrajectoryPointResponseDto> CreateAsync(CreateFlightTrajectoryPointDto dto, CancellationToken ct = default);
    Task<FlightTrajectoryPointResponseDto?> UpdateAsync(long id, UpdateFlightTrajectoryPointDto dto, CancellationToken ct = default);
    Task<bool> DeleteAsync(long id, CancellationToken ct = default);
}

public class FlightTrajectoryPointService : IFlightTrajectoryPointService
{
    private readonly FlightIntelligenceDbContext _db;

    public FlightTrajectoryPointService(FlightIntelligenceDbContext db)
    {
        _db = db;
    }

    public async Task<PagedResult<FlightTrajectoryPointResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default)
    {
        page = Math.Max(1, page);
        pageSize = Math.Clamp(pageSize, 1, 100);

        var query = _db.FlightTrajectoryPoints.AsNoTracking();
        var totalCount = await query.CountAsync(ct);

        var items = await query
            .OrderByDescending(p => p.TimestampUtc)
            .Skip((page - 1) * pageSize)
            .Take(pageSize)
            .Select(p => MapToResponseDto(p))
            .ToListAsync(ct);

        return new PagedResult<FlightTrajectoryPointResponseDto>
        {
            Items = items,
            TotalCount = totalCount,
            Page = page,
            PageSize = pageSize
        };
    }

    public async Task<IReadOnlyList<FlightTrajectoryPointResponseDto>> GetByFlightIdAsync(string flightId, int limit = 500, CancellationToken ct = default)
    {
        limit = Math.Clamp(limit, 1, 2000);

        return await _db.FlightTrajectoryPoints.AsNoTracking()
            .Where(p => p.FlightId == flightId)
            .OrderBy(p => p.TimestampUtc)
            .Take(limit)
            .Select(p => MapToResponseDto(p))
            .ToListAsync(ct);
    }

    public async Task<FlightTrajectoryPointResponseDto?> GetByIdAsync(long id, CancellationToken ct = default)
    {
        var point = await _db.FlightTrajectoryPoints.AsNoTracking()
            .FirstOrDefaultAsync(p => p.TrajectoryPointId == id, ct);

        return point is null ? null : MapToResponseDto(point);
    }

    public async Task<FlightTrajectoryPointResponseDto> CreateAsync(CreateFlightTrajectoryPointDto dto, CancellationToken ct = default)
    {
        var entity = new FlightTrajectoryPoint
        {
            FlightId = dto.FlightId.Trim(),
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

        _db.FlightTrajectoryPoints.Add(entity);
        await _db.SaveChangesAsync(ct);

        return MapToResponseDto(entity);
    }

    public async Task<FlightTrajectoryPointResponseDto?> UpdateAsync(long id, UpdateFlightTrajectoryPointDto dto, CancellationToken ct = default)
    {
        var entity = await _db.FlightTrajectoryPoints.FirstOrDefaultAsync(p => p.TrajectoryPointId == id, ct);
        if (entity is null)
        {
            return null;
        }

        entity.TimestampUtc = dto.TimestampUtc;
        entity.Latitude = dto.Latitude;
        entity.Longitude = dto.Longitude;
        entity.AltitudeFt = dto.AltitudeFt;
        entity.GroundSpeedKt = dto.GroundSpeedKt;
        entity.VerticalRateFpm = dto.VerticalRateFpm;
        entity.TrackDeg = dto.TrackDeg;
        entity.AccelerationKtPerSec = dto.AccelerationKtPerSec;
        entity.TurnRateDegPerSec = dto.TurnRateDegPerSec;
        entity.Phase = dto.Phase.Trim().ToUpperInvariant();

        await _db.SaveChangesAsync(ct);
        return MapToResponseDto(entity);
    }

    public async Task<bool> DeleteAsync(long id, CancellationToken ct = default)
    {
        var entity = await _db.FlightTrajectoryPoints.FirstOrDefaultAsync(p => p.TrajectoryPointId == id, ct);
        if (entity is null)
        {
            return false;
        }

        _db.FlightTrajectoryPoints.Remove(entity);
        await _db.SaveChangesAsync(ct);
        return true;
    }

    private static FlightTrajectoryPointResponseDto MapToResponseDto(FlightTrajectoryPoint p) => new()
    {
        TrajectoryPointId = p.TrajectoryPointId,
        FlightId = p.FlightId,
        TimestampUtc = p.TimestampUtc,
        Latitude = p.Latitude,
        Longitude = p.Longitude,
        AltitudeFt = p.AltitudeFt,
        GroundSpeedKt = p.GroundSpeedKt,
        VerticalRateFpm = p.VerticalRateFpm,
        TrackDeg = p.TrackDeg,
        AccelerationKtPerSec = p.AccelerationKtPerSec,
        TurnRateDegPerSec = p.TurnRateDegPerSec,
        Phase = p.Phase
    };
}
