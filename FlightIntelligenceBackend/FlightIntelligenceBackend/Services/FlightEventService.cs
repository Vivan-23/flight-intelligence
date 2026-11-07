using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Services;

public interface IFlightEventService
{
    Task<PagedResult<FlightEventResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default);
    Task<IReadOnlyList<FlightEventResponseDto>> GetByFlightIdAsync(string flightId, int limit = 200, CancellationToken ct = default);
    Task<FlightEventResponseDto?> GetByIdAsync(long id, CancellationToken ct = default);
    Task<FlightEventResponseDto> CreateAsync(CreateFlightEventDto dto, CancellationToken ct = default);
    Task<FlightEventResponseDto?> UpdateAsync(long id, UpdateFlightEventDto dto, CancellationToken ct = default);
    Task<bool> DeleteAsync(long id, CancellationToken ct = default);
}

public class FlightEventService : IFlightEventService
{
    private readonly FlightIntelligenceDbContext _db;

    public FlightEventService(FlightIntelligenceDbContext db)
    {
        _db = db;
    }

    public async Task<PagedResult<FlightEventResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default)
    {
        page = Math.Max(1, page);
        pageSize = Math.Clamp(pageSize, 1, 100);

        var query = _db.FlightEvents.AsNoTracking();
        var totalCount = await query.CountAsync(ct);

        var items = await query
            .OrderByDescending(e => e.TimestampUtc)
            .Skip((page - 1) * pageSize)
            .Take(pageSize)
            .Select(e => MapToResponseDto(e))
            .ToListAsync(ct);

        return new PagedResult<FlightEventResponseDto>
        {
            Items = items,
            TotalCount = totalCount,
            Page = page,
            PageSize = pageSize
        };
    }

    public async Task<IReadOnlyList<FlightEventResponseDto>> GetByFlightIdAsync(string flightId, int limit = 200, CancellationToken ct = default)
    {
        limit = Math.Clamp(limit, 1, 1000);

        return await _db.FlightEvents.AsNoTracking()
            .Where(e => e.FlightId == flightId)
            .OrderBy(e => e.TimestampUtc)
            .Take(limit)
            .Select(e => MapToResponseDto(e))
            .ToListAsync(ct);
    }

    public async Task<FlightEventResponseDto?> GetByIdAsync(long id, CancellationToken ct = default)
    {
        var ev = await _db.FlightEvents.AsNoTracking()
            .FirstOrDefaultAsync(e => e.EventId == id, ct);

        return ev is null ? null : MapToResponseDto(ev);
    }

    public async Task<FlightEventResponseDto> CreateAsync(CreateFlightEventDto dto, CancellationToken ct = default)
    {
        var entity = new FlightEvent
        {
            FlightId = dto.FlightId.Trim(),
            EventType = dto.EventType.Trim().ToUpperInvariant(),
            TimestampUtc = dto.TimestampUtc ?? DateTimeOffset.UtcNow,
            Description = dto.Description?.Trim(),
            MetadataJson = dto.MetadataJson
        };

        _db.FlightEvents.Add(entity);
        await _db.SaveChangesAsync(ct);

        return MapToResponseDto(entity);
    }

    public async Task<FlightEventResponseDto?> UpdateAsync(long id, UpdateFlightEventDto dto, CancellationToken ct = default)
    {
        var entity = await _db.FlightEvents.FirstOrDefaultAsync(e => e.EventId == id, ct);
        if (entity is null)
        {
            return null;
        }

        entity.EventType = dto.EventType.Trim().ToUpperInvariant();
        if (dto.TimestampUtc.HasValue)
        {
            entity.TimestampUtc = dto.TimestampUtc.Value;
        }
        entity.Description = dto.Description?.Trim();
        entity.MetadataJson = dto.MetadataJson;

        await _db.SaveChangesAsync(ct);
        return MapToResponseDto(entity);
    }

    public async Task<bool> DeleteAsync(long id, CancellationToken ct = default)
    {
        var entity = await _db.FlightEvents.FirstOrDefaultAsync(e => e.EventId == id, ct);
        if (entity is null)
        {
            return false;
        }

        _db.FlightEvents.Remove(entity);
        await _db.SaveChangesAsync(ct);
        return true;
    }

    private static FlightEventResponseDto MapToResponseDto(FlightEvent e) => new()
    {
        EventId = e.EventId,
        FlightId = e.FlightId,
        EventType = e.EventType,
        TimestampUtc = e.TimestampUtc,
        Description = e.Description,
        MetadataJson = e.MetadataJson
    };
}
