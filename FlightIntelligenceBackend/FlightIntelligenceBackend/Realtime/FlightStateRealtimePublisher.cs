using FlightIntelligenceBackend.Models;
using Microsoft.AspNetCore.SignalR;

namespace FlightIntelligenceBackend.Realtime;

public interface IFlightStateRealtimePublisher
{
    Task PublishCommittedAsync(FlightState state, CancellationToken ct);
}

/// <summary>Publishes read-model updates after PostgreSQL has committed them.</summary>
public sealed class FlightStateRealtimePublisher : IFlightStateRealtimePublisher
{
    private readonly IHubContext<FlightStateHub> _hub;

    public FlightStateRealtimePublisher(IHubContext<FlightStateHub> hub)
    {
        _hub = hub;
    }

    public async Task PublishCommittedAsync(FlightState state, CancellationToken ct)
    {
        var payload = new
        {
            flightId = state.FlightId,
            timestampUtc = state.TimestampUtc,
            latitude = state.Latitude,
            longitude = state.Longitude,
            altitudeFt = state.AltitudeFt,
            groundSpeedKt = state.GroundSpeedKt,
            verticalRateFpm = state.VerticalRateFpm,
            trackDeg = state.TrackDeg,
            accelerationKtPerSec = state.AccelerationKtPerSec,
            turnRateDegPerSec = state.TurnRateDegPerSec,
            phase = state.Phase,
        };

        // Dashboard subscribers receive every persisted state; detail pages
        // receive only the flight they explicitly subscribed to.
        await Task.WhenAll(
            _hub.Clients.Group(FlightStateHub.DashboardGroupName)
                .SendAsync("flightStateUpdated", payload, ct),
            _hub.Clients.Group(FlightStateHub.FlightGroup(state.FlightId))
                .SendAsync("flightStateUpdated", payload, ct));
    }
}
