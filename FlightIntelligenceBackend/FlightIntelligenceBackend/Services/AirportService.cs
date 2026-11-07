using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Services;

public interface IAirportService
{
    Task<PagedResult<AirportResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default);
    Task<AirportResponseDto?> GetByIdAsync(int id, CancellationToken ct = default);
    Task<AirportResponseDto?> GetByIcaoAsync(string icaoCode, CancellationToken ct = default);
    Task<AirportResponseDto> CreateAsync(CreateAirportDto dto, CancellationToken ct = default);
    Task<AirportResponseDto?> UpdateAsync(int id, UpdateAirportDto dto, CancellationToken ct = default);
    Task<bool> DeleteAsync(int id, CancellationToken ct = default);
}

public class AirportService : IAirportService
{
    private readonly FlightIntelligenceDbContext _db;

    public AirportService(FlightIntelligenceDbContext db)
    {
        _db = db;
    }

    public async Task<PagedResult<AirportResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default)
    {
        page = Math.Max(1, page);
        pageSize = Math.Clamp(pageSize, 1, 100);

        var query = _db.Airports.AsNoTracking();
        var totalCount = await query.CountAsync(ct);

        var items = await query
            .OrderBy(a => a.Name)
            .Skip((page - 1) * pageSize)
            .Take(pageSize)
            .Select(a => MapToResponseDto(a))
            .ToListAsync(ct);

        return new PagedResult<AirportResponseDto>
        {
            Items = items,
            TotalCount = totalCount,
            Page = page,
            PageSize = pageSize
        };
    }

    public async Task<AirportResponseDto?> GetByIdAsync(int id, CancellationToken ct = default)
    {
        var airport = await _db.Airports.AsNoTracking()
            .FirstOrDefaultAsync(a => a.AirportId == id, ct);

        return airport is null ? null : MapToResponseDto(airport);
    }

    public async Task<AirportResponseDto?> GetByIcaoAsync(string icaoCode, CancellationToken ct = default)
    {
        var airport = await _db.Airports.AsNoTracking()
            .FirstOrDefaultAsync(a => a.IcaoCode == icaoCode.ToUpperInvariant(), ct);

        return airport is null ? null : MapToResponseDto(airport);
    }

    public async Task<AirportResponseDto> CreateAsync(CreateAirportDto dto, CancellationToken ct = default)
    {
        var entity = new Airport
        {
            IcaoCode = dto.IcaoCode.Trim().ToUpperInvariant(),
            IataCode = dto.IataCode?.Trim().ToUpperInvariant(),
            Name = dto.Name.Trim(),
            City = dto.City?.Trim(),
            Country = dto.Country?.Trim(),
            Latitude = dto.Latitude,
            Longitude = dto.Longitude,
            TimeZone = dto.TimeZone?.Trim(),
            ElevationFt = dto.ElevationFt
        };

        _db.Airports.Add(entity);
        await _db.SaveChangesAsync(ct);

        return MapToResponseDto(entity);
    }

    public async Task<AirportResponseDto?> UpdateAsync(int id, UpdateAirportDto dto, CancellationToken ct = default)
    {
        var entity = await _db.Airports.FirstOrDefaultAsync(a => a.AirportId == id, ct);
        if (entity is null)
        {
            return null;
        }

        entity.IcaoCode = dto.IcaoCode.Trim().ToUpperInvariant();
        entity.IataCode = dto.IataCode?.Trim().ToUpperInvariant();
        entity.Name = dto.Name.Trim();
        entity.City = dto.City?.Trim();
        entity.Country = dto.Country?.Trim();
        entity.Latitude = dto.Latitude;
        entity.Longitude = dto.Longitude;
        entity.TimeZone = dto.TimeZone?.Trim();
        entity.ElevationFt = dto.ElevationFt;

        await _db.SaveChangesAsync(ct);
        return MapToResponseDto(entity);
    }

    public async Task<bool> DeleteAsync(int id, CancellationToken ct = default)
    {
        var entity = await _db.Airports.FirstOrDefaultAsync(a => a.AirportId == id, ct);
        if (entity is null)
        {
            return false;
        }

        _db.Airports.Remove(entity);
        await _db.SaveChangesAsync(ct);
        return true;
    }

    private static AirportResponseDto MapToResponseDto(Airport a) => new()
    {
        AirportId = a.AirportId,
        IcaoCode = a.IcaoCode,
        IataCode = a.IataCode,
        Name = a.Name,
        City = a.City,
        Country = a.Country,
        Latitude = a.Latitude,
        Longitude = a.Longitude,
        TimeZone = a.TimeZone,
        ElevationFt = a.ElevationFt
    };
}
