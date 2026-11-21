using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Services;

public interface IWeatherEventService
{
    Task<PagedResult<WeatherEventResponseDto>> GetAllAsync(
        DateTimeOffset? startTime = null,
        DateTimeOffset? endTime = null,
        short? minSeverity = null,
        int page = 1,
        int pageSize = 50,
        CancellationToken ct = default);

    Task<WeatherEventResponseDto?> GetByIdAsync(long id, CancellationToken ct = default);
    Task<WeatherEventResponseDto> CreateAsync(CreateWeatherEventDto dto, CancellationToken ct = default);
    Task<WeatherEventResponseDto?> UpdateAsync(long id, UpdateWeatherEventDto dto, CancellationToken ct = default);
    Task<bool> DeleteAsync(long id, CancellationToken ct = default);
}

public class WeatherEventService : IWeatherEventService
{
    private readonly FlightIntelligenceDbContext _db;

    public WeatherEventService(FlightIntelligenceDbContext db)
    {
        _db = db;
    }

    public async Task<PagedResult<WeatherEventResponseDto>> GetAllAsync(
        DateTimeOffset? startTime = null,
        DateTimeOffset? endTime = null,
        short? minSeverity = null,
        int page = 1,
        int pageSize = 50,
        CancellationToken ct = default)
    {
        page = Math.Max(1, page);
        pageSize = Math.Clamp(pageSize, 1, 100);

        var query = _db.WeatherEvents.AsNoTracking().AsQueryable();

        if (startTime.HasValue)
        {
            query = query.Where(w => w.StartTimeUtc >= startTime.Value);
        }

        if (endTime.HasValue)
        {
            query = query.Where(w => w.StartTimeUtc <= endTime.Value || (w.EndTimeUtc != null && w.EndTimeUtc <= endTime.Value));
        }

        if (minSeverity.HasValue)
        {
            query = query.Where(w => w.Severity >= minSeverity.Value);
        }

        var totalCount = await query.CountAsync(ct);

        var items = await query
            .OrderByDescending(w => w.StartTimeUtc)
            .Skip((page - 1) * pageSize)
            .Take(pageSize)
            .Select(w => MapToResponseDto(w))
            .ToListAsync(ct);

        return new PagedResult<WeatherEventResponseDto>
        {
            Items = items,
            TotalCount = totalCount,
            Page = page,
            PageSize = pageSize
        };
    }

    public async Task<WeatherEventResponseDto?> GetByIdAsync(long id, CancellationToken ct = default)
    {
        var ev = await _db.WeatherEvents.AsNoTracking()
            .FirstOrDefaultAsync(w => w.WeatherEventId == id, ct);

        return ev is null ? null : MapToResponseDto(ev);
    }

    public async Task<WeatherEventResponseDto> CreateAsync(CreateWeatherEventDto dto, CancellationToken ct = default)
    {
        if (dto.EndTimeUtc.HasValue && dto.EndTimeUtc.Value <= dto.StartTimeUtc)
        {
            throw new ArgumentException("Weather event end time must be after start time.");
        }

        var entity = new WeatherEvent
        {
            EventType = dto.EventType.Trim().ToUpperInvariant(),
            Severity = dto.Severity,
            Description = dto.Description?.Trim(),
            CenterLatitude = dto.CenterLatitude,
            CenterLongitude = dto.CenterLongitude,
            RadiusKm = dto.RadiusKm,
            StartTimeUtc = dto.StartTimeUtc,
            EndTimeUtc = dto.EndTimeUtc
        };

        _db.WeatherEvents.Add(entity);
        await _db.SaveChangesAsync(ct);

        return MapToResponseDto(entity);
    }

    public async Task<WeatherEventResponseDto?> UpdateAsync(long id, UpdateWeatherEventDto dto, CancellationToken ct = default)
    {
        if (dto.EndTimeUtc.HasValue && dto.EndTimeUtc.Value <= dto.StartTimeUtc)
        {
            throw new ArgumentException("Weather event end time must be after start time.");
        }

        var entity = await _db.WeatherEvents.FirstOrDefaultAsync(w => w.WeatherEventId == id, ct);
        if (entity is null)
        {
            return null;
        }

        entity.EventType = dto.EventType.Trim().ToUpperInvariant();
        entity.Severity = dto.Severity;
        entity.Description = dto.Description?.Trim();
        entity.CenterLatitude = dto.CenterLatitude;
        entity.CenterLongitude = dto.CenterLongitude;
        entity.RadiusKm = dto.RadiusKm;
        entity.StartTimeUtc = dto.StartTimeUtc;
        entity.EndTimeUtc = dto.EndTimeUtc;

        await _db.SaveChangesAsync(ct);
        return MapToResponseDto(entity);
    }

    public async Task<bool> DeleteAsync(long id, CancellationToken ct = default)
    {
        var entity = await _db.WeatherEvents.FirstOrDefaultAsync(w => w.WeatherEventId == id, ct);
        if (entity is null)
        {
            return false;
        }

        _db.WeatherEvents.Remove(entity);
        await _db.SaveChangesAsync(ct);
        return true;
    }

    private static WeatherEventResponseDto MapToResponseDto(WeatherEvent w) => new()
    {
        WeatherEventId = w.WeatherEventId,
        EventType = w.EventType,
        Severity = w.Severity,
        Description = w.Description,
        CenterLatitude = w.CenterLatitude,
        CenterLongitude = w.CenterLongitude,
        RadiusKm = w.RadiusKm,
        StartTimeUtc = w.StartTimeUtc,
        EndTimeUtc = w.EndTimeUtc
    };
}
