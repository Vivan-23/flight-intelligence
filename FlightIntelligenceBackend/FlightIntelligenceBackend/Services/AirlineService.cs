using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Services;

public interface IAirlineService
{
    Task<PagedResult<AirlineResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default);
    Task<AirlineResponseDto?> GetByIdAsync(int id, CancellationToken ct = default);
    Task<AirlineResponseDto> CreateAsync(CreateAirlineDto dto, CancellationToken ct = default);
    Task<AirlineResponseDto?> UpdateAsync(int id, UpdateAirlineDto dto, CancellationToken ct = default);
    Task<bool> DeleteAsync(int id, CancellationToken ct = default);
}

public class AirlineService : IAirlineService
{
    private readonly FlightIntelligenceDbContext _db;

    public AirlineService(FlightIntelligenceDbContext db)
    {
        _db = db;
    }

    public async Task<PagedResult<AirlineResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default)
    {
        page = Math.Max(1, page);
        pageSize = Math.Clamp(pageSize, 1, 100);

        var query = _db.Airlines.AsNoTracking();
        var totalCount = await query.CountAsync(ct);

        var items = await query
            .OrderBy(a => a.Name)
            .Skip((page - 1) * pageSize)
            .Take(pageSize)
            .Select(a => MapToResponseDto(a))
            .ToListAsync(ct);

        return new PagedResult<AirlineResponseDto>
        {
            Items = items,
            TotalCount = totalCount,
            Page = page,
            PageSize = pageSize
        };
    }

    public async Task<AirlineResponseDto?> GetByIdAsync(int id, CancellationToken ct = default)
    {
        var airline = await _db.Airlines.AsNoTracking()
            .FirstOrDefaultAsync(a => a.AirlineId == id, ct);

        return airline is null ? null : MapToResponseDto(airline);
    }

    public async Task<AirlineResponseDto> CreateAsync(CreateAirlineDto dto, CancellationToken ct = default)
    {
        var entity = new Airline
        {
            Name = dto.Name.Trim(),
            IataCode = dto.IataCode?.Trim().ToUpperInvariant(),
            IcaoCode = dto.IcaoCode?.Trim().ToUpperInvariant(),
            Country = dto.Country?.Trim()
        };

        _db.Airlines.Add(entity);
        await _db.SaveChangesAsync(ct);

        return MapToResponseDto(entity);
    }

    public async Task<AirlineResponseDto?> UpdateAsync(int id, UpdateAirlineDto dto, CancellationToken ct = default)
    {
        var entity = await _db.Airlines.FirstOrDefaultAsync(a => a.AirlineId == id, ct);
        if (entity is null)
        {
            return null;
        }

        entity.Name = dto.Name.Trim();
        entity.IataCode = dto.IataCode?.Trim().ToUpperInvariant();
        entity.IcaoCode = dto.IcaoCode?.Trim().ToUpperInvariant();
        entity.Country = dto.Country?.Trim();

        await _db.SaveChangesAsync(ct);
        return MapToResponseDto(entity);
    }

    public async Task<bool> DeleteAsync(int id, CancellationToken ct = default)
    {
        var entity = await _db.Airlines.FirstOrDefaultAsync(a => a.AirlineId == id, ct);
        if (entity is null)
        {
            return false;
        }

        _db.Airlines.Remove(entity);
        await _db.SaveChangesAsync(ct);
        return true;
    }

    private static AirlineResponseDto MapToResponseDto(Airline a) => new()
    {
        AirlineId = a.AirlineId,
        Name = a.Name,
        IataCode = a.IataCode,
        IcaoCode = a.IcaoCode,
        Country = a.Country
    };
}
