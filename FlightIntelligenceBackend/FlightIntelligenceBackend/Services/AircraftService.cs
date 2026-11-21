using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Services;

public interface IAircraftService
{
    Task<PagedResult<AircraftResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default);
    Task<AircraftResponseDto?> GetByIdAsync(int id, CancellationToken ct = default);
    Task<AircraftResponseDto?> GetByRegistrationAsync(string registration, CancellationToken ct = default);
    Task<AircraftResponseDto> CreateAsync(CreateAircraftDto dto, CancellationToken ct = default);
    Task<AircraftResponseDto?> UpdateAsync(int id, UpdateAircraftDto dto, CancellationToken ct = default);
    Task<bool> DeleteAsync(int id, CancellationToken ct = default);
}

public class AircraftService : IAircraftService
{
    private readonly FlightIntelligenceDbContext _db;

    public AircraftService(FlightIntelligenceDbContext db)
    {
        _db = db;
    }

    public async Task<PagedResult<AircraftResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default)
    {
        page = Math.Max(1, page);
        pageSize = Math.Clamp(pageSize, 1, 100);

        var query = _db.Aircraft.AsNoTracking().Include(a => a.Airline);
        var totalCount = await query.CountAsync(ct);

        var items = await query
            .OrderBy(a => a.AircraftId)
            .Skip((page - 1) * pageSize)
            .Take(pageSize)
            .Select(a => MapToResponseDto(a))
            .ToListAsync(ct);

        return new PagedResult<AircraftResponseDto>
        {
            Items = items,
            TotalCount = totalCount,
            Page = page,
            PageSize = pageSize
        };
    }

    public async Task<AircraftResponseDto?> GetByIdAsync(int id, CancellationToken ct = default)
    {
        var aircraft = await _db.Aircraft.AsNoTracking()
            .Include(a => a.Airline)
            .FirstOrDefaultAsync(a => a.AircraftId == id, ct);

        return aircraft is null ? null : MapToResponseDto(aircraft);
    }

    public async Task<AircraftResponseDto?> GetByRegistrationAsync(string registration, CancellationToken ct = default)
    {
        var aircraft = await _db.Aircraft.AsNoTracking()
            .Include(a => a.Airline)
            .FirstOrDefaultAsync(a => a.Registration == registration.ToUpperInvariant(), ct);

        return aircraft is null ? null : MapToResponseDto(aircraft);
    }

    public async Task<AircraftResponseDto> CreateAsync(CreateAircraftDto dto, CancellationToken ct = default)
    {
        var entity = new Aircraft
        {
            Registration = dto.Registration?.Trim().ToUpperInvariant(),
            Model = dto.Model.Trim(),
            Manufacturer = dto.Manufacturer?.Trim(),
            AirlineId = dto.AirlineId
        };

        _db.Aircraft.Add(entity);
        await _db.SaveChangesAsync(ct);

        // Load airline name if present
        if (entity.AirlineId.HasValue)
        {
            await _db.Entry(entity).Reference(a => a.Airline).LoadAsync(ct);
        }

        return MapToResponseDto(entity);
    }

    public async Task<AircraftResponseDto?> UpdateAsync(int id, UpdateAircraftDto dto, CancellationToken ct = default)
    {
        var entity = await _db.Aircraft.Include(a => a.Airline).FirstOrDefaultAsync(a => a.AircraftId == id, ct);
        if (entity is null)
        {
            return null;
        }

        entity.Registration = dto.Registration?.Trim().ToUpperInvariant();
        entity.Model = dto.Model.Trim();
        entity.Manufacturer = dto.Manufacturer?.Trim();
        entity.AirlineId = dto.AirlineId;

        await _db.SaveChangesAsync(ct);

        if (entity.AirlineId.HasValue && (entity.Airline == null || entity.Airline.AirlineId != entity.AirlineId.Value))
        {
            await _db.Entry(entity).Reference(a => a.Airline).LoadAsync(ct);
        }

        return MapToResponseDto(entity);
    }

    public async Task<bool> DeleteAsync(int id, CancellationToken ct = default)
    {
        var entity = await _db.Aircraft.FirstOrDefaultAsync(a => a.AircraftId == id, ct);
        if (entity is null)
        {
            return false;
        }

        _db.Aircraft.Remove(entity);
        await _db.SaveChangesAsync(ct);
        return true;
    }

    private static AircraftResponseDto MapToResponseDto(Aircraft a) => new()
    {
        AircraftId = a.AircraftId,
        Registration = a.Registration,
        Model = a.Model,
        Manufacturer = a.Manufacturer,
        AirlineId = a.AirlineId,
        AirlineName = a.Airline?.Name
    };
}
