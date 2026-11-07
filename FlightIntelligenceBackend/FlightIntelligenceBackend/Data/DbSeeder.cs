using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;
using Route = FlightIntelligenceBackend.Models.Route;

namespace FlightIntelligenceBackend.Data;

public static class DbSeeder
{
    public static async Task SeedDevelopmentDataAsync(FlightIntelligenceDbContext db, ILogger logger, CancellationToken ct = default)
    {
        logger.LogInformation("Starting development data seeding...");

        // 1. Airports (Ensure VIDP, VABB, VOBL exist)
        var del = await db.Airports.FirstOrDefaultAsync(a => a.IcaoCode == "VIDP", ct);
        if (del == null)
        {
            del = new Airport
            {
                IcaoCode = "VIDP",
                IataCode = "DEL",
                Name = "Indira Gandhi International Airport",
                City = "New Delhi",
                Country = "India",
                Latitude = 28.566500m,
                Longitude = 77.103104m,
                TimeZone = "Asia/Kolkata",
                ElevationFt = 777
            };
            db.Airports.Add(del);
            await db.SaveChangesAsync(ct);
        }

        var bom = await db.Airports.FirstOrDefaultAsync(a => a.IcaoCode == "VABB", ct);
        if (bom == null)
        {
            bom = new Airport
            {
                IcaoCode = "VABB",
                IataCode = "BOM",
                Name = "Chhatrapati Shivaji International Airport",
                City = "Mumbai",
                Country = "India",
                Latitude = 19.088699m,
                Longitude = 72.867897m,
                TimeZone = "Asia/Kolkata",
                ElevationFt = 39
            };
            db.Airports.Add(bom);
            await db.SaveChangesAsync(ct);
        }

        var blr = await db.Airports.FirstOrDefaultAsync(a => a.IcaoCode == "VOBL", ct);
        if (blr == null)
        {
            blr = new Airport
            {
                IcaoCode = "VOBL",
                IataCode = "BLR",
                Name = "Kempegowda International Airport",
                City = "Bangalore",
                Country = "India",
                Latitude = 13.197900m,
                Longitude = 77.706299m,
                TimeZone = "Asia/Kolkata",
                ElevationFt = 3000
            };
            db.Airports.Add(blr);
            await db.SaveChangesAsync(ct);
        }

        // 2. Airlines (Air India, IndiGo)
        var airIndia = await db.Airlines.FirstOrDefaultAsync(a => a.IcaoCode == "AIC", ct);
        if (airIndia == null)
        {
            airIndia = new Airline
            {
                Name = "Air India",
                IataCode = "AI",
                IcaoCode = "AIC",
                Country = "India"
            };
            db.Airlines.Add(airIndia);
            await db.SaveChangesAsync(ct);
        }

        var indigo = await db.Airlines.FirstOrDefaultAsync(a => a.IcaoCode == "IGO", ct);
        if (indigo == null)
        {
            indigo = new Airline
            {
                Name = "IndiGo",
                IataCode = "6E",
                IcaoCode = "IGO",
                Country = "India"
            };
            db.Airlines.Add(indigo);
            await db.SaveChangesAsync(ct);
        }

        // 3. Aircraft (VT-EXA, VT-IFP, VT-ANB)
        var ac1 = await db.Aircraft.FirstOrDefaultAsync(a => a.Registration == "VT-EXA", ct);
        if (ac1 == null)
        {
            ac1 = new Aircraft
            {
                Registration = "VT-EXA",
                Model = "Airbus A320-251N",
                Manufacturer = "Airbus",
                AirlineId = airIndia.AirlineId
            };
            db.Aircraft.Add(ac1);
        }

        var ac2 = await db.Aircraft.FirstOrDefaultAsync(a => a.Registration == "VT-IFP", ct);
        if (ac2 == null)
        {
            ac2 = new Aircraft
            {
                Registration = "VT-IFP",
                Model = "Airbus A321-271NX",
                Manufacturer = "Airbus",
                AirlineId = indigo.AirlineId
            };
            db.Aircraft.Add(ac2);
        }

        var ac3 = await db.Aircraft.FirstOrDefaultAsync(a => a.Registration == "VT-ANB", ct);
        if (ac3 == null)
        {
            ac3 = new Aircraft
            {
                Registration = "VT-ANB",
                Model = "Boeing 787-8 Dreamliner",
                Manufacturer = "Boeing",
                AirlineId = airIndia.AirlineId
            };
            db.Aircraft.Add(ac3);
        }
        await db.SaveChangesAsync(ct);

        // 4. Routes (DEL -> BOM, BOM -> BLR)
        var route1 = await db.Routes.FirstOrDefaultAsync(r => r.OriginAirportId == del.AirportId && r.DestinationAirportId == bom.AirportId, ct);
        if (route1 == null)
        {
            route1 = new Route
            {
                OriginAirportId = del.AirportId,
                DestinationAirportId = bom.AirportId,
                DistanceKm = 1148.00m
            };
            db.Routes.Add(route1);
        }

        var route2 = await db.Routes.FirstOrDefaultAsync(r => r.OriginAirportId == bom.AirportId && r.DestinationAirportId == blr.AirportId, ct);
        if (route2 == null)
        {
            route2 = new Route
            {
                OriginAirportId = bom.AirportId,
                DestinationAirportId = blr.AirportId,
                DistanceKm = 842.00m
            };
            db.Routes.Add(route2);
        }
        await db.SaveChangesAsync(ct);

        // 5. Flight Schedules
        var sched1 = await db.FlightSchedules.FirstOrDefaultAsync(s => s.FlightNumber == "AI101" && s.AirlineId == airIndia.AirlineId, ct);
        if (sched1 == null)
        {
            sched1 = new FlightSchedule
            {
                FlightNumber = "AI101",
                AirlineId = airIndia.AirlineId,
                AircraftId = ac1.AircraftId,
                RouteId = route1.RouteId,
                ScheduledDepartureUtc = new DateTimeOffset(2026, 10, 18, 8, 0, 0, TimeSpan.Zero),
                ScheduledArrivalUtc = new DateTimeOffset(2026, 10, 18, 10, 15, 0, TimeSpan.Zero),
                OperatingDays = 127,
                EffectiveFrom = new DateOnly(2026, 1, 1),
                EffectiveTo = new DateOnly(2026, 12, 31)
            };
            db.FlightSchedules.Add(sched1);
        }

        var sched2 = await db.FlightSchedules.FirstOrDefaultAsync(s => s.FlightNumber == "6E202" && s.AirlineId == indigo.AirlineId, ct);
        if (sched2 == null)
        {
            sched2 = new FlightSchedule
            {
                FlightNumber = "6E202",
                AirlineId = indigo.AirlineId,
                AircraftId = ac2.AircraftId,
                RouteId = route2.RouteId,
                ScheduledDepartureUtc = new DateTimeOffset(2026, 10, 18, 11, 30, 0, TimeSpan.Zero),
                ScheduledArrivalUtc = new DateTimeOffset(2026, 10, 18, 13, 10, 0, TimeSpan.Zero),
                OperatingDays = 127,
                EffectiveFrom = new DateOnly(2026, 1, 1),
                EffectiveTo = new DateOnly(2026, 12, 31)
            };
            db.FlightSchedules.Add(sched2);
        }
        await db.SaveChangesAsync(ct);

        // 6. Flights
        var f1 = await db.Flights.FirstOrDefaultAsync(f => f.FlightId == "FL-AI101-20261018", ct);
        if (f1 == null)
        {
            f1 = new Flight
            {
                FlightId = "FL-AI101-20261018",
                ScheduleId = sched1.ScheduleId,
                AirlineId = airIndia.AirlineId,
                AircraftId = ac1.AircraftId,
                FlightNumber = "AI101",
                OriginAirportId = del.AirportId,
                DestinationAirportId = bom.AirportId,
                RouteId = route1.RouteId,
                ScheduledDepartureUtc = new DateTimeOffset(2026, 10, 18, 8, 0, 0, TimeSpan.Zero),
                ScheduledArrivalUtc = new DateTimeOffset(2026, 10, 18, 10, 15, 0, TimeSpan.Zero),
                ActualDepartureUtc = new DateTimeOffset(2026, 10, 18, 8, 5, 0, TimeSpan.Zero),
                Status = "AIRBORNE",
                DelayMinutes = 5
            };
            db.Flights.Add(f1);
        }

        var f2 = await db.Flights.FirstOrDefaultAsync(f => f.FlightId == "FL-6E202-20261018", ct);
        if (f2 == null)
        {
            f2 = new Flight
            {
                FlightId = "FL-6E202-20261018",
                ScheduleId = sched2.ScheduleId,
                AirlineId = indigo.AirlineId,
                AircraftId = ac2.AircraftId,
                FlightNumber = "6E202",
                OriginAirportId = bom.AirportId,
                DestinationAirportId = blr.AirportId,
                RouteId = route2.RouteId,
                ScheduledDepartureUtc = new DateTimeOffset(2026, 10, 18, 11, 30, 0, TimeSpan.Zero),
                ScheduledArrivalUtc = new DateTimeOffset(2026, 10, 18, 13, 10, 0, TimeSpan.Zero),
                Status = "SCHEDULED",
                DelayMinutes = 0
            };
            db.Flights.Add(f2);
        }

        var f3 = await db.Flights.FirstOrDefaultAsync(f => f.FlightId == "FL-AI102-20261018", ct);
        if (f3 == null)
        {
            f3 = new Flight
            {
                FlightId = "FL-AI102-20261018",
                BaseFlightId = "FL-AI101-20261018",
                AirlineId = airIndia.AirlineId,
                AircraftId = ac3.AircraftId,
                FlightNumber = "AI102",
                OriginAirportId = bom.AirportId,
                DestinationAirportId = del.AirportId,
                ScheduledDepartureUtc = new DateTimeOffset(2026, 10, 18, 14, 0, 0, TimeSpan.Zero),
                ScheduledArrivalUtc = new DateTimeOffset(2026, 10, 18, 16, 15, 0, TimeSpan.Zero),
                Status = "SCHEDULED",
                IsExtraFlight = true
            };
            db.Flights.Add(f3);
        }
        await db.SaveChangesAsync(ct);

        // 7. Flight States
        var s1 = await db.FlightStates.FirstOrDefaultAsync(s => s.FlightId == "FL-AI101-20261018", ct);
        if (s1 == null)
        {
            s1 = new FlightState
            {
                FlightId = "FL-AI101-20261018",
                TimestampUtc = new DateTimeOffset(2026, 10, 18, 9, 10, 0, TimeSpan.Zero),
                Latitude = 24.120500m,
                Longitude = 75.340200m,
                AltitudeFt = 34000.00m,
                GroundSpeedKt = 450.00m,
                VerticalRateFpm = 0.00m,
                TrackDeg = 198.500m,
                Phase = "ENROUTE"
            };
            db.FlightStates.Add(s1);
        }

        var s2 = await db.FlightStates.FirstOrDefaultAsync(s => s.FlightId == "FL-6E202-20261018", ct);
        if (s2 == null)
        {
            s2 = new FlightState
            {
                FlightId = "FL-6E202-20261018",
                TimestampUtc = new DateTimeOffset(2026, 10, 18, 11, 0, 0, TimeSpan.Zero),
                Latitude = 19.088699m,
                Longitude = 72.867897m,
                AltitudeFt = 39.00m,
                GroundSpeedKt = 0.00m,
                VerticalRateFpm = 0.00m,
                TrackDeg = 0.000m,
                Phase = "GROUND"
            };
            db.FlightStates.Add(s2);
        }
        await db.SaveChangesAsync(ct);

        // 8. Trajectory Points
        var ptCount = await db.FlightTrajectoryPoints.CountAsync(p => p.FlightId == "FL-AI101-20261018", ct);
        if (ptCount == 0)
        {
            db.FlightTrajectoryPoints.AddRange(
                new FlightTrajectoryPoint
                {
                    FlightId = "FL-AI101-20261018",
                    TimestampUtc = new DateTimeOffset(2026, 10, 18, 8, 5, 0, TimeSpan.Zero),
                    Latitude = 28.566500m,
                    Longitude = 77.103104m,
                    AltitudeFt = 777.00m,
                    GroundSpeedKt = 140.00m,
                    VerticalRateFpm = 1800.00m,
                    TrackDeg = 260.000m,
                    Phase = "TAKEOFF"
                },
                new FlightTrajectoryPoint
                {
                    FlightId = "FL-AI101-20261018",
                    TimestampUtc = new DateTimeOffset(2026, 10, 18, 8, 20, 0, TimeSpan.Zero),
                    Latitude = 27.200000m,
                    Longitude = 76.500000m,
                    AltitudeFt = 18000.00m,
                    GroundSpeedKt = 320.00m,
                    VerticalRateFpm = 1200.00m,
                    TrackDeg = 205.000m,
                    Phase = "CLIMB"
                },
                new FlightTrajectoryPoint
                {
                    FlightId = "FL-AI101-20261018",
                    TimestampUtc = new DateTimeOffset(2026, 10, 18, 8, 45, 0, TimeSpan.Zero),
                    Latitude = 25.500000m,
                    Longitude = 75.800000m,
                    AltitudeFt = 34000.00m,
                    GroundSpeedKt = 450.00m,
                    VerticalRateFpm = 0.00m,
                    TrackDeg = 198.500m,
                    Phase = "ENROUTE"
                },
                new FlightTrajectoryPoint
                {
                    FlightId = "FL-AI101-20261018",
                    TimestampUtc = new DateTimeOffset(2026, 10, 18, 9, 10, 0, TimeSpan.Zero),
                    Latitude = 24.120500m,
                    Longitude = 75.340200m,
                    AltitudeFt = 34000.00m,
                    GroundSpeedKt = 450.00m,
                    VerticalRateFpm = 0.00m,
                    TrackDeg = 198.500m,
                    Phase = "ENROUTE"
                }
            );
            await db.SaveChangesAsync(ct);
        }

        // 9. Flight Events
        var evCount = await db.FlightEvents.CountAsync(e => e.FlightId == "FL-AI101-20261018", ct);
        if (evCount == 0)
        {
            db.FlightEvents.AddRange(
                new FlightEvent
                {
                    FlightId = "FL-AI101-20261018",
                    EventType = "DEPARTURE",
                    TimestampUtc = new DateTimeOffset(2026, 10, 18, 8, 5, 0, TimeSpan.Zero),
                    Description = "Flight airborne from runway 29R at DEL",
                    MetadataJson = "{\"runway\": \"29R\", \"gate\": \"T3-42\"}"
                },
                new FlightEvent
                {
                    FlightId = "FL-AI101-20261018",
                    EventType = "STATUS_CHANGE",
                    TimestampUtc = new DateTimeOffset(2026, 10, 18, 8, 45, 0, TimeSpan.Zero),
                    Description = "Cruising level FL340 reached",
                    MetadataJson = "{\"assigned_flight_level\": 340, \"squawk\": \"4215\"}"
                }
            );
            await db.SaveChangesAsync(ct);
        }

        // 10. Weather Events
        var weCount = await db.WeatherEvents.CountAsync(w => w.EventType == "THUNDERSTORM", ct);
        if (weCount == 0)
        {
            db.WeatherEvents.AddRange(
                new WeatherEvent
                {
                    EventType = "THUNDERSTORM",
                    Severity = 4,
                    Description = "Severe convective thunderstorms with tops above FL400",
                    CenterLatitude = 19.500000m,
                    CenterLongitude = 74.200000m,
                    RadiusKm = 85.00m,
                    StartTimeUtc = new DateTimeOffset(2026, 10, 18, 7, 0, 0, TimeSpan.Zero),
                    EndTimeUtc = new DateTimeOffset(2026, 10, 18, 12, 0, 0, TimeSpan.Zero)
                },
                new WeatherEvent
                {
                    EventType = "TURBULENCE",
                    Severity = 2,
                    Description = "Moderate clear air turbulence reported between FL320 and FL360",
                    CenterLatitude = 23.800000m,
                    CenterLongitude = 75.900000m,
                    RadiusKm = 120.00m,
                    StartTimeUtc = new DateTimeOffset(2026, 10, 18, 8, 30, 0, TimeSpan.Zero),
                    EndTimeUtc = new DateTimeOffset(2026, 10, 18, 11, 0, 0, TimeSpan.Zero)
                }
            );
            await db.SaveChangesAsync(ct);
        }

        logger.LogInformation("Development data seeding complete.");
    }
}
