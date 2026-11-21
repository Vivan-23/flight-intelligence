using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Services;

public interface IFlightScheduleService
{
    Task<PagedResult<FlightScheduleResponseDto>> GetAllAsync(int? airlineId = null, int page = 1, int pageSize = 50, CancellationToken ct = default);
    Task<FlightScheduleResponseDto?> GetByIdAsync(int id, CancellationToken ct = default);
    Task<FlightScheduleResponseDto> CreateAsync(CreateFlightScheduleDto dto, CancellationToken ct = default);
    Task<FlightScheduleResponseDto?> UpdateAsync(int id, UpdateFlightScheduleDto dto, CancellationToken ct = default);
    Task<bool> DeleteAsync(int id, CancellationToken ct = default);
}

public class FlightScheduleService : IFlightScheduleService
{
    private readonly FlightIntelligenceDbContext _db;

    public FlightScheduleService(FlightIntelligenceDbContext db)
    {
        _db = db;
    }

    public async Task<PagedResult<FlightScheduleResponseDto>> GetAllAsync(int? airlineId = null, int page = 1, int pageSize = 50, CancellationToken ct = default)
    {
        page = Math.Max(1, page);
        pageSize = Math.Clamp(pageSize, 1, 100);

        var query = _db.FlightSchedules.AsNoTracking()
            .Include(s => s.Airline)
            .Include(s => s.Aircraft)
            .Include(s => s.Route)
            .AsQueryable();

        if (airlineId.HasValue)
        {
            query = query.Where(s => s.AirlineId == airlineId.Value);
        }

        var totalCount = await query.CountAsync(ct);

        var items = await query
            .OrderBy(s => s.ScheduleId)
            .Skip((page - 1) * pageSize)
            .Take(pageSize)
            .Select(s => MapToResponseDto(s))
            .ToListAsync(ct);

        return new PagedResult<FlightScheduleResponseDto>
        {
            Items = items,
            TotalCount = totalCount,
            Page = page,
            PageSize = pageSize
        };
    }

    public async Task<FlightScheduleResponseDto?> GetByIdAsync(int id, CancellationToken ct = default)
    {
        var schedule = await _db.FlightSchedules.AsNoTracking()
            .Include(s => s.Airline)
            .Include(s => s.Aircraft)
            .Include(s => s.Route)
            .FirstOrDefaultAsync(s => s.ScheduleId == id, ct);

        return schedule is null ? null : MapToResponseDto(schedule);
    }

    public async Task<FlightScheduleResponseDto> CreateAsync(CreateFlightScheduleDto dto, CancellationToken ct = default)
    {
        if (dto.ScheduledArrivalUtc <= dto.ScheduledDepartureUtc)
        {
            throw new ArgumentException("Scheduled arrival must be after scheduled departure.");
        }

        if (dto.EffectiveTo.HasValue && dto.EffectiveTo.Value < dto.EffectiveFrom)
        {
            throw new ArgumentException("Effective to date cannot be earlier than effective from date.");
        }

        var entity = new FlightSchedule
        {
            FlightNumber = dto.FlightNumber.Trim().ToUpperInvariant(),
            AirlineId = dto.AirlineId,
            AircraftId = dto.AircraftId,
            RouteId = dto.RouteId,
            ScheduledDepartureUtc = dto.ScheduledDepartureUtc,
            ScheduledArrivalUtc = dto.ScheduledArrivalUtc,
            OperatingDays = dto.OperatingDays,
            EffectiveFrom = dto.EffectiveFrom,
            EffectiveTo = dto.EffectiveTo
        };

        _db.FlightSchedules.Add(entity);
        await _db.SaveChangesAsync(ct);

        await _db.Entry(entity).Reference(s => s.Airline).LoadAsync(ct);
        if (entity.AircraftId.HasValue)
        {
            await _db.Entry(entity).Reference(s => s.Aircraft).LoadAsync(ct);
        }

        return MapToResponseDto(entity);
    }

    public async Task<FlightScheduleResponseDto?> UpdateAsync(int id, UpdateFlightScheduleDto dto, CancellationToken ct = default)
    {
        if (dto.ScheduledArrivalUtc <= dto.ScheduledDepartureUtc)
        {
            throw new ArgumentException("Scheduled arrival must be after scheduled departure.");
        }

        if (dto.EffectiveTo.HasValue && dto.EffectiveTo.Value < dto.EffectiveFrom)
        {
            throw new ArgumentException("Effective to date cannot be earlier than effective from date.");
        }

        var entity = await _db.FlightSchedules
            .Include(s => s.Airline)
            .Include(s => s.Aircraft)
            .FirstOrDefaultAsync(s => s.ScheduleId == id, ct);

        if (entity is null)
        {
            return null;
        }

        entity.FlightNumber = dto.FlightNumber.Trim().ToUpperInvariant();
        entity.AirlineId = dto.AirlineId;
        entity.AircraftId = dto.AircraftId;
        entity.RouteId = dto.RouteId;
        entity.ScheduledDepartureUtc = dto.ScheduledDepartureUtc;
        entity.ScheduledArrivalUtc = dto.ScheduledArrivalUtc;
        entity.OperatingDays = dto.OperatingDays;
        entity.EffectiveFrom = dto.EffectiveFrom;
        entity.EffectiveTo = dto.EffectiveTo;

        await _db.SaveChangesAsync(ct);

        await _db.Entry(entity).Reference(s => s.Airline).LoadAsync(ct);
        if (entity.AircraftId.HasValue)
        {
            await _db.Entry(entity).Reference(s => s.Aircraft).LoadAsync(ct);
        }

        return MapToResponseDto(entity);
    }

    public async Task<bool> DeleteAsync(int id, CancellationToken ct = default)
    {
        var entity = await _db.FlightSchedules.FirstOrDefaultAsync(s => s.ScheduleId == id, ct);
        if (entity is null)
        {
            return false;
        }

        _db.FlightSchedules.Remove(entity);
        await _db.SaveChangesAsync(ct);
        return true;
    }

    private static FlightScheduleResponseDto MapToResponseDto(FlightSchedule s) => new()
    {
        ScheduleId = s.ScheduleId,
        FlightNumber = s.FlightNumber,
        AirlineId = s.AirlineId,
        AirlineName = s.Airline?.Name,
        AircraftId = s.AircraftId,
        AircraftModel = s.Aircraft?.Model,
        RouteId = s.RouteId,
        ScheduledDepartureUtc = s.ScheduledDepartureUtc,
        ScheduledArrivalUtc = s.ScheduledArrivalUtc,
        OperatingDays = s.OperatingDays,
        EffectiveFrom = s.EffectiveFrom,
        EffectiveTo = s.EffectiveTo
    };
}
