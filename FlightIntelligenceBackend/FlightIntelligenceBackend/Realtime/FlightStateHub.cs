using Microsoft.AspNetCore.SignalR;

namespace FlightIntelligenceBackend.Realtime;

/// <summary>
/// Browser-facing live-update endpoint. It receives no simulation data itself;
/// only the persisted-message consumer broadcasts after a successful commit.
/// </summary>
public sealed class FlightStateHub : Hub
{
    private const string DashboardGroup = "flight-dashboard";

    public Task SubscribeToDashboard() =>
        Groups.AddToGroupAsync(Context.ConnectionId, DashboardGroup);

    public Task UnsubscribeFromDashboard() =>
        Groups.RemoveFromGroupAsync(Context.ConnectionId, DashboardGroup);

    public Task SubscribeToFlight(string flightId)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(flightId);
        return Groups.AddToGroupAsync(Context.ConnectionId, FlightGroup(flightId));
    }

    public Task UnsubscribeFromFlight(string flightId)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(flightId);
        return Groups.RemoveFromGroupAsync(Context.ConnectionId, FlightGroup(flightId));
    }

    internal static string FlightGroup(string flightId) => $"flight:{flightId.Trim()}";
    internal static string DashboardGroupName => DashboardGroup;
}
