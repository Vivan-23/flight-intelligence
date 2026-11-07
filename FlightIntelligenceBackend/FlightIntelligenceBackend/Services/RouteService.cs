using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;
using Route = FlightIntelligenceBackend.Models.Route;

namespace FlightIntelligenceBackend.Services;

public interface IRouteService
{
    Task<PagedResult<RouteResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default);
    Task<RouteResponseDto?> GetByIdAsync(int id, CancellationToken ct = default);
    Task<RouteResponseDto?> GetByAirportsAsync(int originAirportId, int destinationAirportId, CancellationToken ct = default);
    Task<RouteResponseDto> CreateAsync(CreateRouteDto dto, CancellationToken ct = default);
    Task<RouteResponseDto?> UpdateAsync(int id, UpdateRouteDto dto, CancellationToken ct = default);
    Task<bool> DeleteAsync(int id, CancellationToken ct = default);
}

public class RouteService : IRouteService
{
    private readonly FlightIntelligenceDbContext _db;

    public RouteService(FlightIntelligenceDbContext db)
    {
        _db = db;
    }

    public async Task<PagedResult<RouteResponseDto>> GetAllAsync(int page = 1, int pageSize = 50, CancellationToken ct = default)
    {
        page = Math.Max(1, page);
        pageSize = Math.Clamp(pageSize, 1, 100);

        var query = _db.Routes.AsNoTracking()
            .Include(r => r.OriginAirport)
            .Include(r => r.DestinationAirport);

        var totalCount = await query.CountAsync(ct);

        var items = await query
            .OrderBy(r => r.RouteId)
            .Skip((page - 1) * pageSize)
            .Take(pageSize)
            .Select(r => MapToResponseDto(r))
            .ToListAsync(ct);

        return new PagedResult<RouteResponseDto>
        {
            Items = items,
            TotalCount = totalCount,
            Page = page,
            PageSize = pageSize
        };
    }

    public async Task<RouteResponseDto?> GetByIdAsync(int id, CancellationToken ct = default)
    {
        var route = await _db.Routes.AsNoTracking()
            .Include(r => r.OriginAirport)
            .Include(r => r.DestinationAirport)
            .FirstOrDefaultAsync(r => r.RouteId == id, ct);

        return route is null ? null : MapToResponseDto(route);
    }

    public async Task<RouteResponseDto?> GetByAirportsAsync(int originAirportId, int destinationAirportId, CancellationToken ct = default)
    {
        var route = await _db.Routes.AsNoTracking()
            .Include(r => r.OriginAirport)
            .Include(r => r.DestinationAirport)
            .FirstOrDefaultAsync(r => r.OriginAirportId == originAirportId && r.DestinationAirportId == destinationAirportId, ct);

        return route is null ? null : MapToResponseDto(route);
    }

    public async Task<RouteResponseDto> CreateAsync(CreateRouteDto dto, CancellationToken ct = default)
    {
        if (dto.OriginAirportId == dto.DestinationAirportId)
        {
            throw new ArgumentException("Origin and destination airports must be different.");
        }

        var entity = new Route
        {
            OriginAirportId = dto.OriginAirportId,
            DestinationAirportId = dto.DestinationAirportId,
            DistanceKm = dto.DistanceKm
        };

        _db.Routes.Add(entity);
        await _db.SaveChangesAsync(ct);

        await _db.Entry(entity).Reference(r => r.OriginAirport).LoadAsync(ct);
        await _db.Entry(entity).Reference(r => r.DestinationAirport).LoadAsync(ct);

        return MapToResponseDto(entity);
    }

    public async Task<RouteResponseDto?> UpdateAsync(int id, UpdateRouteDto dto, CancellationToken ct = default)
    {
        if (dto.OriginAirportId == dto.DestinationAirportId)
        {
            throw new ArgumentException("Origin and destination airports must be different.");
        }

        var entity = await _db.Routes
            .Include(r => r.OriginAirport)
            .Include(r => r.DestinationAirport)
            .FirstOrDefaultAsync(r => r.RouteId == id, ct);

        if (entity is null)
        {
            return null;
        }

        entity.OriginAirportId = dto.OriginAirportId;
        entity.DestinationAirportId = dto.DestinationAirportId;
        entity.DistanceKm = dto.DistanceKm;

        await _db.SaveChangesAsync(ct);

        await _db.Entry(entity).Reference(r => r.OriginAirport).LoadAsync(ct);
        await _db.Entry(entity).Reference(r => r.DestinationAirport).LoadAsync(ct);

        return MapToResponseDto(entity);
    }

    public async Task<bool> DeleteAsync(int id, CancellationToken ct = default)
    {
        var entity = await _db.Routes.FirstOrDefaultAsync(r => r.RouteId == id, ct);
        if (entity is null)
        {
            return false;
        }

        _db.Routes.Remove(entity);
        await _db.SaveChangesAsync(ct);
        return true;
    }

    private static RouteResponseDto MapToResponseDto(Route r) => new()
    {
        RouteId = r.RouteId,
        OriginAirportId = r.OriginAirportId,
        OriginAirportIcao = r.OriginAirport?.IcaoCode,
        OriginAirportName = r.OriginAirport?.Name,
        DestinationAirportId = r.DestinationAirportId,
        DestinationAirportIcao = r.DestinationAirport?.IcaoCode,
        DestinationAirportName = r.DestinationAirport?.Name,
        DistanceKm = r.DistanceKm
    };
}
