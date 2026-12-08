using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Dtos;
using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;

namespace FlightIntelligenceBackend.Services;

public interface IFlightService
{
    Task<PagedResult<FlightResponseDto>> GetAllAsync(
        string? status = null,
        int? originAirportId = null,
        int? destinationAirportId = null,
        string? flightNumber = null,
        int page = 1,
        int pageSize = 50,
        CancellationToken ct = default,
        string? runPrefix = null);

    Task<FlightResponseDto?> GetByIdAsync(string flightId, CancellationToken ct = default);
    Task<FlightResponseDto> CreateAsync(CreateFlightDto dto, CancellationToken ct = default);
    Task<FlightResponseDto?> UpdateAsync(string flightId, UpdateFlightDto dto, CancellationToken ct = default);
    Task<bool> DeleteAsync(string flightId, CancellationToken ct = default);

    // Flight-specific query operations
    Task<PagedResult<FlightResponseDto>> GetByStatusAsync(string status, int page = 1, int pageSize = 50, CancellationToken ct = default);
    Task<PagedResult<FlightResponseDto>> GetDepartingFlightsAsync(int airportId, int page = 1, int pageSize = 50, CancellationToken ct = default);
    Task<PagedResult<FlightResponseDto>> GetArrivingFlightsAsync(int airportId, int page = 1, int pageSize = 50, CancellationToken ct = default);
}

public class FlightService : IFlightService
{
    private readonly FlightIntelligenceDbContext _db;

    public FlightService(FlightIntelligenceDbContext db)
    {
        _db = db;
    }

    public async Task<PagedResult<FlightResponseDto>> GetAllAsync(
        string? status = null,
        int? originAirportId = null,
        int? destinationAirportId = null,
        string? flightNumber = null,
        int page = 1,
        int pageSize = 50,
        CancellationToken ct = default,
        string? runPrefix = null)
    {
        page = Math.Max(1, page);
        pageSize = Math.Clamp(pageSize, 1, 100);

        var query = _db.Flights.AsNoTracking()
            .Include(f => f.Airline)
            .Include(f => f.Aircraft)
            .Include(f => f.OriginAirport)
            .Include(f => f.DestinationAirport)
            .AsQueryable();

        if (!string.IsNullOrWhiteSpace(runPrefix))
            query = query.Where(f => f.FlightId.StartsWith(runPrefix + "-"));

        if (!string.IsNullOrWhiteSpace(status))
        {
            var cleanStatus = status.Trim().ToUpperInvariant();
            query = query.Where(f => f.Status == cleanStatus);
        }

        if (originAirportId.HasValue)
        {
            query = query.Where(f => f.OriginAirportId == originAirportId.Value);
        }

        if (destinationAirportId.HasValue)
        {
            query = query.Where(f => f.DestinationAirportId == destinationAirportId.Value);
        }

        if (!string.IsNullOrWhiteSpace(flightNumber))
        {
            var cleanNumber = flightNumber.Trim().ToUpperInvariant();
            query = query.Where(f => f.FlightNumber == cleanNumber);
        }

        var totalCount = await query.CountAsync(ct);

        var items = await query
            .OrderByDescending(f => f.ScheduledDepartureUtc)
            .Skip((page - 1) * pageSize)
            .Take(pageSize)
            .Select(f => MapToResponseDto(f))
            .ToListAsync(ct);

        return new PagedResult<FlightResponseDto>
        {
            Items = items,
            TotalCount = totalCount,
            Page = page,
            PageSize = pageSize
        };
    }

    public async Task<FlightResponseDto?> GetByIdAsync(string flightId, CancellationToken ct = default)
    {
        var flight = await _db.Flights.AsNoTracking()
            .Include(f => f.Airline)
            .Include(f => f.Aircraft)
            .Include(f => f.OriginAirport)
            .Include(f => f.DestinationAirport)
            .FirstOrDefaultAsync(f => f.FlightId == flightId, ct);

        return flight is null ? null : MapToResponseDto(flight);
    }

    public async Task<FlightResponseDto> CreateAsync(CreateFlightDto dto, CancellationToken ct = default)
    {
        if (dto.ScheduledArrivalUtc <= dto.ScheduledDepartureUtc)
        {
            throw new ArgumentException("Scheduled arrival must be after scheduled departure.");
        }

        if (dto.ActualArrivalUtc.HasValue && dto.ActualDepartureUtc.HasValue && dto.ActualArrivalUtc < dto.ActualDepartureUtc)
        {
            throw new ArgumentException("Actual arrival cannot be earlier than actual departure.");
        }

        var entity = new Flight
        {
            FlightId = dto.FlightId.Trim(),
            ScheduleId = dto.ScheduleId,
            BaseFlightId = dto.BaseFlightId?.Trim(),
            AirlineId = dto.AirlineId,
            AircraftId = dto.AircraftId,
            FlightNumber = dto.FlightNumber.Trim().ToUpperInvariant(),
            OriginAirportId = dto.OriginAirportId,
            DestinationAirportId = dto.DestinationAirportId,
            RouteId = dto.RouteId,
            ScheduledDepartureUtc = dto.ScheduledDepartureUtc,
            ScheduledArrivalUtc = dto.ScheduledArrivalUtc,
            ActualDepartureUtc = dto.ActualDepartureUtc,
            ActualArrivalUtc = dto.ActualArrivalUtc,
            Status = string.IsNullOrWhiteSpace(dto.Status) ? "SCHEDULED" : dto.Status.Trim().ToUpperInvariant(),
            DelayMinutes = dto.DelayMinutes,
            IsExtraFlight = dto.IsExtraFlight,
            IsRerouted = dto.IsRerouted,
            CreatedAtUtc = DateTimeOffset.UtcNow
        };

        _db.Flights.Add(entity);
        await _db.SaveChangesAsync(ct);

        await _db.Entry(entity).Reference(f => f.Airline).LoadAsync(ct);
        await _db.Entry(entity).Reference(f => f.OriginAirport).LoadAsync(ct);
        await _db.Entry(entity).Reference(f => f.DestinationAirport).LoadAsync(ct);
        if (entity.AircraftId.HasValue)
        {
            await _db.Entry(entity).Reference(f => f.Aircraft).LoadAsync(ct);
        }

        return MapToResponseDto(entity);
    }

    public async Task<FlightResponseDto?> UpdateAsync(string flightId, UpdateFlightDto dto, CancellationToken ct = default)
    {
        if (dto.ScheduledArrivalUtc <= dto.ScheduledDepartureUtc)
        {
            throw new ArgumentException("Scheduled arrival must be after scheduled departure.");
        }

        if (dto.ActualArrivalUtc.HasValue && dto.ActualDepartureUtc.HasValue && dto.ActualArrivalUtc < dto.ActualDepartureUtc)
        {
            throw new ArgumentException("Actual arrival cannot be earlier than actual departure.");
        }

        var entity = await _db.Flights
            .Include(f => f.Airline)
            .Include(f => f.Aircraft)
            .Include(f => f.OriginAirport)
            .Include(f => f.DestinationAirport)
            .FirstOrDefaultAsync(f => f.FlightId == flightId, ct);

        if (entity is null)
        {
            return null;
        }

        entity.ScheduleId = dto.ScheduleId;
        entity.BaseFlightId = dto.BaseFlightId?.Trim();
        entity.AirlineId = dto.AirlineId;
        entity.AircraftId = dto.AircraftId;
        entity.FlightNumber = dto.FlightNumber.Trim().ToUpperInvariant();
        entity.OriginAirportId = dto.OriginAirportId;
        entity.DestinationAirportId = dto.DestinationAirportId;
        entity.RouteId = dto.RouteId;
        entity.ScheduledDepartureUtc = dto.ScheduledDepartureUtc;
        entity.ScheduledArrivalUtc = dto.ScheduledArrivalUtc;
        entity.ActualDepartureUtc = dto.ActualDepartureUtc;
        entity.ActualArrivalUtc = dto.ActualArrivalUtc;
        entity.Status = dto.Status.Trim().ToUpperInvariant();
        entity.DelayMinutes = dto.DelayMinutes;
        entity.IsExtraFlight = dto.IsExtraFlight;
        entity.IsRerouted = dto.IsRerouted;

        await _db.SaveChangesAsync(ct);

        return MapToResponseDto(entity);
    }

    public async Task<bool> DeleteAsync(string flightId, CancellationToken ct = default)
    {
        var entity = await _db.Flights.FirstOrDefaultAsync(f => f.FlightId == flightId, ct);
        if (entity is null)
        {
            return false;
        }

        _db.Flights.Remove(entity);
        await _db.SaveChangesAsync(ct);
        return true;
    }

    public Task<PagedResult<FlightResponseDto>> GetByStatusAsync(string status, int page = 1, int pageSize = 50, CancellationToken ct = default)
    {
        return GetAllAsync(status: status, page: page, pageSize: pageSize, ct: ct);
    }

    public Task<PagedResult<FlightResponseDto>> GetDepartingFlightsAsync(int airportId, int page = 1, int pageSize = 50, CancellationToken ct = default)
    {
        return GetAllAsync(originAirportId: airportId, page: page, pageSize: pageSize, ct: ct);
    }

    public Task<PagedResult<FlightResponseDto>> GetArrivingFlightsAsync(int airportId, int page = 1, int pageSize = 50, CancellationToken ct = default)
    {
        return GetAllAsync(destinationAirportId: airportId, page: page, pageSize: pageSize, ct: ct);
    }

    internal static FlightResponseDto MapToResponseDto(Flight f) => new()
    {
        FlightId = f.FlightId,
        ScheduleId = f.ScheduleId,
        BaseFlightId = f.BaseFlightId,
        AirlineId = f.AirlineId,
        AirlineName = f.Airline?.Name,
        AircraftId = f.AircraftId,
        AircraftRegistration = f.Aircraft?.Registration,
        FlightNumber = f.FlightNumber,
        OriginAirportId = f.OriginAirportId,
        OriginAirportIcao = f.OriginAirport?.IcaoCode,
        DestinationAirportId = f.DestinationAirportId,
        DestinationAirportIcao = f.DestinationAirport?.IcaoCode,
        RouteId = f.RouteId,
        ScheduledDepartureUtc = f.ScheduledDepartureUtc,
        ScheduledArrivalUtc = f.ScheduledArrivalUtc,
        ActualDepartureUtc = f.ActualDepartureUtc,
        ActualArrivalUtc = f.ActualArrivalUtc,
        Status = f.Status,
        DelayMinutes = f.DelayMinutes,
        IsExtraFlight = f.IsExtraFlight,
        IsRerouted = f.IsRerouted,
        CreatedAtUtc = f.CreatedAtUtc
    };
}
