using FlightIntelligenceBackend.Models;
using Microsoft.EntityFrameworkCore;
using Route = FlightIntelligenceBackend.Models.Route;

namespace FlightIntelligenceBackend.Data;

public class FlightIntelligenceDbContext : DbContext
{
    public FlightIntelligenceDbContext(DbContextOptions<FlightIntelligenceDbContext> options)
        : base(options)
    {
    }

    public DbSet<Airport> Airports => Set<Airport>();
    public DbSet<Airline> Airlines => Set<Airline>();
    public DbSet<Aircraft> Aircraft => Set<Aircraft>();
    public DbSet<Route> Routes => Set<Route>();
    public DbSet<FlightSchedule> FlightSchedules => Set<FlightSchedule>();
    public DbSet<Flight> Flights => Set<Flight>();
    public DbSet<FlightState> FlightStates => Set<FlightState>();
    public DbSet<QueueInboxMessage> QueueInboxMessages => Set<QueueInboxMessage>();
    public DbSet<FlightTrajectoryPoint> FlightTrajectoryPoints => Set<FlightTrajectoryPoint>();
    public DbSet<FlightEvent> FlightEvents => Set<FlightEvent>();
    public DbSet<WeatherEvent> WeatherEvents => Set<WeatherEvent>();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        base.OnModelCreating(modelBuilder);

        // -------------------------------------------------------------
        // 1. airports
        // -------------------------------------------------------------
        modelBuilder.Entity<Airport>(entity =>
        {
            entity.ToTable("airports");

            entity.HasKey(e => e.AirportId)
                  .HasName("airports_pkey");

            entity.Property(e => e.AirportId)
                  .HasColumnName("airport_id")
                  .UseIdentityAlwaysColumn();

            entity.Property(e => e.IcaoCode)
                  .HasColumnName("icao_code")
                  .HasMaxLength(4)
                  .IsRequired();

            entity.Property(e => e.IataCode)
                  .HasColumnName("iata_code")
                  .HasMaxLength(3);

            entity.Property(e => e.Name)
                  .HasColumnName("name")
                  .HasMaxLength(150)
                  .IsRequired();

            entity.Property(e => e.City)
                  .HasColumnName("city")
                  .HasMaxLength(100);

            entity.Property(e => e.Country)
                  .HasColumnName("country")
                  .HasMaxLength(100);

            entity.Property(e => e.Latitude)
                  .HasColumnName("latitude")
                  .HasPrecision(9, 6)
                  .IsRequired();

            entity.Property(e => e.Longitude)
                  .HasColumnName("longitude")
                  .HasPrecision(9, 6)
                  .IsRequired();

            entity.Property(e => e.TimeZone)
                  .HasColumnName("time_zone")
                  .HasMaxLength(100);

            entity.Property(e => e.ElevationFt)
                  .HasColumnName("elevation_ft");

            entity.HasIndex(e => e.IcaoCode, "airports_icao_code_key")
                  .IsUnique();

            entity.HasIndex(e => e.IataCode, "airports_iata_code_key")
                  .IsUnique();
        });

        // -------------------------------------------------------------
        // 2. airlines
        // -------------------------------------------------------------
        modelBuilder.Entity<Airline>(entity =>
        {
            entity.ToTable("airlines");

            entity.HasKey(e => e.AirlineId)
                  .HasName("airlines_pkey");

            entity.Property(e => e.AirlineId)
                  .HasColumnName("airline_id")
                  .UseIdentityAlwaysColumn();

            entity.Property(e => e.Name)
                  .HasColumnName("name")
                  .HasMaxLength(150)
                  .IsRequired();

            entity.Property(e => e.IataCode)
                  .HasColumnName("iata_code")
                  .HasMaxLength(3);

            entity.Property(e => e.IcaoCode)
                  .HasColumnName("icao_code")
                  .HasMaxLength(4);

            entity.Property(e => e.Country)
                  .HasColumnName("country")
                  .HasMaxLength(100);

            entity.HasIndex(e => e.IataCode, "airlines_iata_code_key")
                  .IsUnique();

            entity.HasIndex(e => e.IcaoCode, "airlines_icao_code_key")
                  .IsUnique();
        });

        // -------------------------------------------------------------
        // 3. aircraft
        // -------------------------------------------------------------
        modelBuilder.Entity<Aircraft>(entity =>
        {
            entity.ToTable("aircraft");

            entity.HasKey(e => e.AircraftId)
                  .HasName("aircraft_pkey");

            entity.Property(e => e.AircraftId)
                  .HasColumnName("aircraft_id")
                  .UseIdentityAlwaysColumn();

            entity.Property(e => e.Registration)
                  .HasColumnName("registration")
                  .HasMaxLength(20);

            entity.Property(e => e.Model)
                  .HasColumnName("model")
                  .HasMaxLength(100)
                  .IsRequired();

            entity.Property(e => e.Manufacturer)
                  .HasColumnName("manufacturer")
                  .HasMaxLength(100);

            entity.Property(e => e.AirlineId)
                  .HasColumnName("airline_id");

            entity.HasIndex(e => e.Registration, "aircraft_registration_key")
                  .IsUnique();

            entity.HasOne(e => e.Airline)
                  .WithMany(a => a.Aircraft)
                  .HasForeignKey(e => e.AirlineId)
                  .OnDelete(DeleteBehavior.SetNull)
                  .HasConstraintName("aircraft_airline_id_fkey");
        });

        // -------------------------------------------------------------
        // 4. routes
        // -------------------------------------------------------------
        modelBuilder.Entity<Route>(entity =>
        {
            entity.ToTable("routes");

            entity.HasKey(e => e.RouteId)
                  .HasName("routes_pkey");

            entity.Property(e => e.RouteId)
                  .HasColumnName("route_id")
                  .UseIdentityAlwaysColumn();

            entity.Property(e => e.OriginAirportId)
                  .HasColumnName("origin_airport_id")
                  .IsRequired();

            entity.Property(e => e.DestinationAirportId)
                  .HasColumnName("destination_airport_id")
                  .IsRequired();

            entity.Property(e => e.DistanceKm)
                  .HasColumnName("distance_km")
                  .HasPrecision(10, 2)
                  .IsRequired();

            entity.HasIndex(e => new { e.OriginAirportId, e.DestinationAirportId }, "uq_route")
                  .IsUnique();

            entity.HasOne(e => e.OriginAirport)
                  .WithMany(a => a.OriginRoutes)
                  .HasForeignKey(e => e.OriginAirportId)
                  .OnDelete(DeleteBehavior.Restrict)
                  .HasConstraintName("routes_origin_airport_id_fkey");

            entity.HasOne(e => e.DestinationAirport)
                  .WithMany(a => a.DestinationRoutes)
                  .HasForeignKey(e => e.DestinationAirportId)
                  .OnDelete(DeleteBehavior.Restrict)
                  .HasConstraintName("routes_destination_airport_id_fkey");
        });

        // -------------------------------------------------------------
        // 5. flight_schedules
        // -------------------------------------------------------------
        modelBuilder.Entity<FlightSchedule>(entity =>
        {
            entity.ToTable("flight_schedules");

            entity.HasKey(e => e.ScheduleId)
                  .HasName("flight_schedules_pkey");

            entity.Property(e => e.ScheduleId)
                  .HasColumnName("schedule_id")
                  .UseIdentityAlwaysColumn();

            entity.Property(e => e.FlightNumber)
                  .HasColumnName("flight_number")
                  .HasMaxLength(20)
                  .IsRequired();

            entity.Property(e => e.AirlineId)
                  .HasColumnName("airline_id")
                  .IsRequired();

            entity.Property(e => e.AircraftId)
                  .HasColumnName("aircraft_id");

            entity.Property(e => e.RouteId)
                  .HasColumnName("route_id")
                  .IsRequired();

            entity.Property(e => e.ScheduledDepartureUtc)
                  .HasColumnName("scheduled_departure_utc")
                  .IsRequired();

            entity.Property(e => e.ScheduledArrivalUtc)
                  .HasColumnName("scheduled_arrival_utc")
                  .IsRequired();

            entity.Property(e => e.OperatingDays)
                  .HasColumnName("operating_days")
                  .IsRequired();

            entity.Property(e => e.EffectiveFrom)
                  .HasColumnName("effective_from")
                  .HasColumnType("date")
                  .IsRequired();

            entity.Property(e => e.EffectiveTo)
                  .HasColumnName("effective_to")
                  .HasColumnType("date");

            entity.HasIndex(e => e.AirlineId, "idx_schedules_airline");

            entity.HasOne(e => e.Airline)
                  .WithMany(a => a.FlightSchedules)
                  .HasForeignKey(e => e.AirlineId)
                  .OnDelete(DeleteBehavior.Restrict)
                  .HasConstraintName("flight_schedules_airline_id_fkey");

            entity.HasOne(e => e.Aircraft)
                  .WithMany(a => a.FlightSchedules)
                  .HasForeignKey(e => e.AircraftId)
                  .OnDelete(DeleteBehavior.SetNull)
                  .HasConstraintName("flight_schedules_aircraft_id_fkey");

            entity.HasOne(e => e.Route)
                  .WithMany(r => r.FlightSchedules)
                  .HasForeignKey(e => e.RouteId)
                  .OnDelete(DeleteBehavior.Restrict)
                  .HasConstraintName("flight_schedules_route_id_fkey");
        });

        // -------------------------------------------------------------
        // 6. flights
        // -------------------------------------------------------------
        modelBuilder.Entity<Flight>(entity =>
        {
            entity.ToTable("flights");

            entity.HasKey(e => e.FlightId)
                  .HasName("flights_pkey");

            entity.Property(e => e.FlightId)
                  .HasColumnName("flight_id")
                  .HasMaxLength(50)
                  .ValueGeneratedNever();

            entity.Property(e => e.ScheduleId)
                  .HasColumnName("schedule_id");

            entity.Property(e => e.BaseFlightId)
                  .HasColumnName("base_flight_id")
                  .HasMaxLength(50);

            entity.Property(e => e.AirlineId)
                  .HasColumnName("airline_id")
                  .IsRequired();

            entity.Property(e => e.AircraftId)
                  .HasColumnName("aircraft_id");

            entity.Property(e => e.FlightNumber)
                  .HasColumnName("flight_number")
                  .HasMaxLength(20)
                  .IsRequired();

            entity.Property(e => e.OriginAirportId)
                  .HasColumnName("origin_airport_id")
                  .IsRequired();

            entity.Property(e => e.DestinationAirportId)
                  .HasColumnName("destination_airport_id")
                  .IsRequired();

            entity.Property(e => e.RouteId)
                  .HasColumnName("route_id");

            entity.Property(e => e.ScheduledDepartureUtc)
                  .HasColumnName("scheduled_departure_utc")
                  .IsRequired();

            entity.Property(e => e.ScheduledArrivalUtc)
                  .HasColumnName("scheduled_arrival_utc")
                  .IsRequired();

            entity.Property(e => e.ActualDepartureUtc)
                  .HasColumnName("actual_departure_utc");

            entity.Property(e => e.ActualArrivalUtc)
                  .HasColumnName("actual_arrival_utc");

            entity.Property(e => e.Status)
                  .HasColumnName("status")
                  .HasMaxLength(20)
                  .HasDefaultValue("SCHEDULED")
                  .IsRequired();

            entity.Property(e => e.DelayMinutes)
                  .HasColumnName("delay_minutes")
                  .HasDefaultValue(0)
                  .IsRequired();

            entity.Property(e => e.IsExtraFlight)
                  .HasColumnName("is_extra_flight")
                  .HasDefaultValue(false)
                  .IsRequired();

            entity.Property(e => e.IsRerouted)
                  .HasColumnName("is_rerouted")
                  .HasDefaultValue(false)
                  .IsRequired();

            entity.Property(e => e.CreatedAtUtc)
                  .HasColumnName("created_at_utc")
                  .HasDefaultValueSql("now()")
                  .IsRequired();

            entity.HasIndex(e => e.FlightNumber, "idx_flights_number");
            entity.HasIndex(e => e.OriginAirportId, "idx_flights_origin");
            entity.HasIndex(e => e.DestinationAirportId, "idx_flights_destination");
            entity.HasIndex(e => e.ScheduledDepartureUtc, "idx_flights_departure");
            entity.HasIndex(e => e.Status, "idx_flights_status");

            entity.HasOne(e => e.Schedule)
                  .WithMany(s => s.Flights)
                  .HasForeignKey(e => e.ScheduleId)
                  .OnDelete(DeleteBehavior.SetNull)
                  .HasConstraintName("flights_schedule_id_fkey");

            entity.HasOne(e => e.BaseFlight)
                  .WithMany(f => f.DerivedFlights)
                  .HasForeignKey(e => e.BaseFlightId)
                  .OnDelete(DeleteBehavior.SetNull)
                  .HasConstraintName("fk_base_flight");

            entity.HasOne(e => e.Airline)
                  .WithMany(a => a.Flights)
                  .HasForeignKey(e => e.AirlineId)
                  .OnDelete(DeleteBehavior.Restrict)
                  .HasConstraintName("flights_airline_id_fkey");

            entity.HasOne(e => e.Aircraft)
                  .WithMany(a => a.Flights)
                  .HasForeignKey(e => e.AircraftId)
                  .OnDelete(DeleteBehavior.SetNull)
                  .HasConstraintName("flights_aircraft_id_fkey");

            entity.HasOne(e => e.OriginAirport)
                  .WithMany(a => a.DepartingFlights)
                  .HasForeignKey(e => e.OriginAirportId)
                  .OnDelete(DeleteBehavior.Restrict)
                  .HasConstraintName("flights_origin_airport_id_fkey");

            entity.HasOne(e => e.DestinationAirport)
                  .WithMany(a => a.ArrivingFlights)
                  .HasForeignKey(e => e.DestinationAirportId)
                  .OnDelete(DeleteBehavior.Restrict)
                  .HasConstraintName("flights_destination_airport_id_fkey");

            entity.HasOne(e => e.Route)
                  .WithMany(r => r.Flights)
                  .HasForeignKey(e => e.RouteId)
                  .OnDelete(DeleteBehavior.SetNull)
                  .HasConstraintName("flights_route_id_fkey");
        });

        // -------------------------------------------------------------
        // 7a. queue_inbox_messages (idempotent RabbitMQ processing)
        // -------------------------------------------------------------
        modelBuilder.Entity<QueueInboxMessage>(entity =>
        {
            entity.ToTable("queue_inbox_messages");
            entity.HasKey(e => e.EventId).HasName("queue_inbox_messages_pkey");
            entity.Property(e => e.EventId).HasColumnName("event_id");
            entity.Property(e => e.EventType).HasColumnName("event_type").HasMaxLength(100).IsRequired();
            entity.Property(e => e.ReceivedAtUtc).HasColumnName("received_at_utc").IsRequired();
            entity.Property(e => e.FlightId).HasColumnName("flight_id").HasMaxLength(50);
            entity.Property(e => e.TimestampUtc).HasColumnName("timestamp_utc");
            entity.HasIndex(e => new { e.FlightId, e.TimestampUtc }).HasDatabaseName("ix_queue_inbox_flight_time");
        });

        // -------------------------------------------------------------
        // 7. flight_states (1-to-1 with flights)
        // -------------------------------------------------------------
        modelBuilder.Entity<FlightState>(entity =>
        {
            entity.ToTable("flight_states");

            entity.HasKey(e => e.FlightId)
                  .HasName("flight_states_pkey");

            entity.Property(e => e.FlightId)
                  .HasColumnName("flight_id")
                  .HasMaxLength(50)
                  .ValueGeneratedNever();

            entity.Property(e => e.TimestampUtc)
                  .HasColumnName("timestamp_utc")
                  .IsRequired();

            entity.Property(e => e.Latitude)
                  .HasColumnName("latitude")
                  .HasPrecision(9, 6)
                  .IsRequired();

            entity.Property(e => e.Longitude)
                  .HasColumnName("longitude")
                  .HasPrecision(9, 6)
                  .IsRequired();

            entity.Property(e => e.AltitudeFt)
                  .HasColumnName("altitude_ft")
                  .HasPrecision(10, 2);

            entity.Property(e => e.GroundSpeedKt)
                  .HasColumnName("ground_speed_kt")
                  .HasPrecision(10, 2);

            entity.Property(e => e.VerticalRateFpm)
                  .HasColumnName("vertical_rate_fpm")
                  .HasPrecision(10, 2);

            entity.Property(e => e.TrackDeg)
                  .HasColumnName("track_deg")
                  .HasPrecision(7, 3);

            entity.Property(e => e.AccelerationKtPerSec)
                  .HasColumnName("acceleration_kt_per_sec")
                  .HasPrecision(10, 5);

            entity.Property(e => e.TurnRateDegPerSec)
                  .HasColumnName("turn_rate_deg_per_sec")
                  .HasPrecision(10, 5);

            entity.Property(e => e.Phase)
                  .HasColumnName("phase")
                  .HasMaxLength(20)
                  .IsRequired();

            entity.HasOne(e => e.Flight)
                  .WithOne(f => f.State)
                  .HasForeignKey<FlightState>(e => e.FlightId)
                  .OnDelete(DeleteBehavior.Cascade)
                  .HasConstraintName("flight_states_flight_id_fkey");
        });

        // -------------------------------------------------------------
        // 8. flight_trajectory_points
        // -------------------------------------------------------------
        modelBuilder.Entity<FlightTrajectoryPoint>(entity =>
        {
            entity.ToTable("flight_trajectory_points");

            entity.HasKey(e => e.TrajectoryPointId)
                  .HasName("flight_trajectory_points_pkey");

            entity.Property(e => e.TrajectoryPointId)
                  .HasColumnName("trajectory_point_id")
                  .UseIdentityAlwaysColumn();

            entity.Property(e => e.FlightId)
                  .HasColumnName("flight_id")
                  .HasMaxLength(50)
                  .IsRequired();

            entity.Property(e => e.TimestampUtc)
                  .HasColumnName("timestamp_utc")
                  .IsRequired();

            entity.Property(e => e.Latitude)
                  .HasColumnName("latitude")
                  .HasPrecision(9, 6)
                  .IsRequired();

            entity.Property(e => e.Longitude)
                  .HasColumnName("longitude")
                  .HasPrecision(9, 6)
                  .IsRequired();

            entity.Property(e => e.AltitudeFt)
                  .HasColumnName("altitude_ft")
                  .HasPrecision(10, 2);

            entity.Property(e => e.GroundSpeedKt)
                  .HasColumnName("ground_speed_kt")
                  .HasPrecision(10, 2);

            entity.Property(e => e.VerticalRateFpm)
                  .HasColumnName("vertical_rate_fpm")
                  .HasPrecision(10, 2);

            entity.Property(e => e.TrackDeg)
                  .HasColumnName("track_deg")
                  .HasPrecision(7, 3);

            entity.Property(e => e.AccelerationKtPerSec)
                  .HasColumnName("acceleration_kt_per_sec")
                  .HasPrecision(10, 5);

            entity.Property(e => e.TurnRateDegPerSec)
                  .HasColumnName("turn_rate_deg_per_sec")
                  .HasPrecision(10, 5);

            entity.Property(e => e.Phase)
                  .HasColumnName("phase")
                  .HasMaxLength(20)
                  .IsRequired();

            entity.HasIndex(e => new { e.FlightId, e.TimestampUtc }, "uq_flight_trajectory_time")
                  .IsUnique();

            entity.HasIndex(e => e.TimestampUtc, "idx_trajectory_timestamp");

            entity.HasOne(e => e.Flight)
                  .WithMany(f => f.TrajectoryPoints)
                  .HasForeignKey(e => e.FlightId)
                  .OnDelete(DeleteBehavior.Cascade)
                  .HasConstraintName("flight_trajectory_points_flight_id_fkey");
        });

        // -------------------------------------------------------------
        // 9. flight_events
        // -------------------------------------------------------------
        modelBuilder.Entity<FlightEvent>(entity =>
        {
            entity.ToTable("flight_events");

            entity.HasKey(e => e.EventId)
                  .HasName("flight_events_pkey");

            entity.Property(e => e.EventId)
                  .HasColumnName("event_id")
                  .UseIdentityAlwaysColumn();

            entity.Property(e => e.FlightId)
                  .HasColumnName("flight_id")
                  .HasMaxLength(50)
                  .IsRequired();

            entity.Property(e => e.EventType)
                  .HasColumnName("event_type")
                  .HasMaxLength(30)
                  .IsRequired();

            entity.Property(e => e.TimestampUtc)
                  .HasColumnName("timestamp_utc")
                  .HasDefaultValueSql("now()")
                  .IsRequired();

            entity.Property(e => e.Description)
                  .HasColumnName("description");

            entity.Property(e => e.MetadataJson)
                  .HasColumnName("metadata_json")
                  .HasColumnType("jsonb");

            entity.HasIndex(e => e.TimestampUtc, "idx_flight_events_timestamp");

            entity.HasOne(e => e.Flight)
                  .WithMany(f => f.Events)
                  .HasForeignKey(e => e.FlightId)
                  .OnDelete(DeleteBehavior.Cascade)
                  .HasConstraintName("flight_events_flight_id_fkey");
        });

        // -------------------------------------------------------------
        // 10. weather_events
        // -------------------------------------------------------------
        modelBuilder.Entity<WeatherEvent>(entity =>
        {
            entity.ToTable("weather_events");

            entity.HasKey(e => e.WeatherEventId)
                  .HasName("weather_events_pkey");

            entity.Property(e => e.WeatherEventId)
                  .HasColumnName("weather_event_id")
                  .UseIdentityAlwaysColumn();

            entity.Property(e => e.EventType)
                  .HasColumnName("event_type")
                  .HasMaxLength(40)
                  .IsRequired();

            entity.Property(e => e.Severity)
                  .HasColumnName("severity")
                  .IsRequired();

            entity.Property(e => e.Description)
                  .HasColumnName("description");

            entity.Property(e => e.CenterLatitude)
                  .HasColumnName("center_latitude")
                  .HasPrecision(9, 6)
                  .IsRequired();

            entity.Property(e => e.CenterLongitude)
                  .HasColumnName("center_longitude")
                  .HasPrecision(9, 6)
                  .IsRequired();

            entity.Property(e => e.RadiusKm)
                  .HasColumnName("radius_km")
                  .HasPrecision(10, 2)
                  .IsRequired();

            entity.Property(e => e.StartTimeUtc)
                  .HasColumnName("start_time_utc")
                  .IsRequired();

            entity.Property(e => e.EndTimeUtc)
                  .HasColumnName("end_time_utc");

            entity.HasIndex(e => new { e.StartTimeUtc, e.EndTimeUtc }, "idx_weather_time_window");
        });
    }
}
