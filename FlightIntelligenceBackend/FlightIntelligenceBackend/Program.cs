using FlightIntelligenceBackend.Data;
using FlightIntelligenceBackend.Messaging;
using FlightIntelligenceBackend.Realtime;
using FlightIntelligenceBackend.Services;
using Microsoft.EntityFrameworkCore;
using Microsoft.AspNetCore.HttpOverrides;
using Prometheus;
using RabbitMQ.Client;

var builder = WebApplication.CreateBuilder(args);

// Load .env file if present in workspace root or application folder for local developer convenience
LoadDotEnvIntoConfiguration(builder.Configuration, builder.Environment.ContentRootPath);

// 1. Connection string configuration and validation
var connectionString = builder.Configuration.GetConnectionString("FlightIntelligenceDb");

if (string.IsNullOrWhiteSpace(connectionString) || connectionString.Contains("YOUR_POSTGRES_PASSWORD", StringComparison.OrdinalIgnoreCase))
{
    throw new InvalidOperationException(
        "Database connection string 'FlightIntelligenceDb' is missing or unconfigured. " +
        "Please provide a valid PostgreSQL connection string in appsettings.json or via the 'ConnectionStrings__FlightIntelligenceDb' environment variable.");
}
// 2. DbContext registration
builder.Services.AddDbContext<FlightIntelligenceDbContext>(options =>
{
    options.UseNpgsql(connectionString);
});

// 3. Register service layer dependencies
builder.Services.AddScoped<IAirportService, AirportService>();
builder.Services.AddScoped<IAirlineService, AirlineService>();
builder.Services.AddScoped<IAircraftService, AircraftService>();
builder.Services.AddScoped<IRouteService, RouteService>();
builder.Services.AddScoped<IFlightScheduleService, FlightScheduleService>();
builder.Services.AddScoped<IFlightService, FlightService>();
builder.Services.AddScoped<IFlightStateService, FlightStateService>();
builder.Services.AddScoped<IFlightTrajectoryPointService, FlightTrajectoryPointService>();
builder.Services.AddScoped<IFlightEventService, FlightEventService>();
builder.Services.AddScoped<IWeatherEventService, WeatherEventService>();
builder.Services.AddSingleton<IFlightStateRealtimePublisher, FlightStateRealtimePublisher>();
builder.Services.AddSignalR();
builder.Services.Configure<ForwardedHeadersOptions>(options =>
{
    // The API is private to the Docker network.  NGINX is the only public
    // entry point and supplies these headers after terminating HTTPS.
    options.ForwardedHeaders = ForwardedHeaders.XForwardedFor | ForwardedHeaders.XForwardedProto;
    options.KnownIPNetworks.Clear();
    options.KnownProxies.Clear();
});
builder.Services.AddCors(options =>
{
    options.AddPolicy("local-frontend", policy => policy
        .WithOrigins("http://localhost:3000", "http://localhost:5173")
        .AllowAnyHeader()
        .AllowAnyMethod()
        .AllowCredentials());
});

var rabbitMqUri = builder.Configuration["RabbitMq:Uri"];
if (!string.IsNullOrWhiteSpace(rabbitMqUri))
{
    builder.Services.AddSingleton(new ConnectionFactory { Uri = new Uri(rabbitMqUri) });
    builder.Services.AddHostedService<RabbitMqFlightStateConsumer>();
}

// 4. Controller registration
builder.Services.AddControllers()
    .AddJsonOptions(options =>
    {
        options.JsonSerializerOptions.DefaultIgnoreCondition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull;
    });

// 5. Swagger & OpenAPI documentation
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen(options =>
{
    options.SwaggerDoc("v1", new()
    {
        Title = "Flight Intelligence API",
        Version = "v1",
        Description = "Foundational CRUD & Data-Access API for Flight Intelligence"
    });
});

builder.Services.AddOpenApi();

var app = builder.Build();

// Must run before HTTPS redirection so a request forwarded by NGINX with
// X-Forwarded-Proto: https does not get redirected in a loop.
app.UseForwardedHeaders();

// This records low-cardinality HTTP request count, duration and in-progress
// metrics. The /metrics endpoint remains private to the Docker network, where
// the Prometheus service scrapes it directly.
app.UseHttpMetrics(options => options.ReduceStatusCodeCardinality());

var backendRunId = Guid.NewGuid().ToString();
app.MapGet("/health", () => Results.Ok(new { status = "ok", runId = backendRunId }));

// The repository currently has no EF Core migration files.  EnsureCreated
// gives the Docker development database its schema on first startup.
using (var scope = app.Services.CreateScope())
{
    var db = scope.ServiceProvider.GetRequiredService<FlightIntelligenceDbContext>();
    await db.Database.EnsureCreatedAsync();
    // Durable command audit and worker lease; safe for existing databases.
    await db.Database.ExecuteSqlRawAsync("""
        CREATE TABLE IF NOT EXISTS simulation_control_worker (
            singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
            run_id uuid NOT NULL, queue_name text NOT NULL,
            simulation_time timestamptz NOT NULL, heartbeat_at timestamptz NOT NULL
        );
        ALTER TABLE simulation_control_worker ADD COLUMN IF NOT EXISTS flight_prefix text NOT NULL DEFAULT '';
        ALTER TABLE simulation_control_worker ADD COLUMN IF NOT EXISTS traffic_min integer;
        ALTER TABLE simulation_control_worker ADD COLUMN IF NOT EXISTS traffic_max integer;
        ALTER TABLE simulation_control_worker ADD COLUMN IF NOT EXISTS airborne integer;
        CREATE TABLE IF NOT EXISTS simulation_control_runs (
            run_id uuid PRIMARY KEY, flight_prefix text NOT NULL,
            started_simulation timestamptz NOT NULL, started_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS simulation_control_commands (
            id uuid PRIMARY KEY, run_id uuid NOT NULL, kind text NOT NULL,
            payload jsonb NOT NULL, status text NOT NULL, result text,
            created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS idx_simulation_commands_created ON simulation_control_commands(created_at DESC);
        CREATE TABLE IF NOT EXISTS simulation_weekly_events (
            run_id uuid NOT NULL, event_index integer NOT NULL, payload jsonb NOT NULL,
            PRIMARY KEY(run_id,event_index)
        );
        """);
    // Existing development databases were created before the inbox table was
    // introduced, so make this additive schema update safe to rerun.
    await db.Database.ExecuteSqlRawAsync("""
        CREATE TABLE IF NOT EXISTS queue_inbox_messages (
            event_id uuid PRIMARY KEY,
            event_type character varying(100) NOT NULL,
            received_at_utc timestamp with time zone NOT NULL
        )
        """);
    // Additive upgrade for databases created before recovery-aware inbox rows.
    await db.Database.ExecuteSqlRawAsync("""
        ALTER TABLE queue_inbox_messages ADD COLUMN IF NOT EXISTS flight_id character varying(50);
        ALTER TABLE queue_inbox_messages ADD COLUMN IF NOT EXISTS timestamp_utc timestamp with time zone;
        CREATE INDEX IF NOT EXISTS ix_queue_inbox_flight_time ON queue_inbox_messages (flight_id, timestamp_utc);
        """);
}
// Configure the HTTP request pipeline.
if (app.Environment.IsDevelopment())
{
    app.UseSwagger();
    app.UseSwaggerUI(c =>
    {
        c.SwaggerEndpoint("/swagger/v1/swagger.json", "Flight Intelligence API v1");
        c.RoutePrefix = "swagger";
    });
    app.MapOpenApi();
}

// Redirect root URL to Swagger UI
app.MapGet("/", () => Results.Redirect("/swagger"));

app.UseHttpsRedirection();

app.UseCors("local-frontend");

app.UseAuthorization();

app.MapControllers();
app.MapHub<FlightStateHub>("/hubs/flight-states");
app.MapMetrics("/metrics");

app.Run();


// Local helper to load .env variables into ConfigurationManager without committing secrets
static void LoadDotEnvIntoConfiguration(ConfigurationManager config, string contentRoot)
{
    var candidates = new[]
    {
        Path.Combine(contentRoot, ".env"),
        Path.Combine(contentRoot, "..", ".env"),
        Path.Combine(contentRoot, "..", "..", ".env")
    };

    foreach (var path in candidates)
    {
        if (File.Exists(path))
        {
            var dict = new Dictionary<string, string?>();
            foreach (var rawLine in File.ReadAllLines(path))
            {
                var line = rawLine.Trim();
                if (string.IsNullOrEmpty(line) || line.StartsWith('#'))
                {
                    continue;
                }

                var separatorIndex = line.IndexOf('=');
                if (separatorIndex > 0)
                {
                    var key = line[..separatorIndex].Trim().Replace("__", ":");
                    var value = line[(separatorIndex + 1)..].Trim().Trim('"').Trim('\'');
                    dict[key] = value;
                }
            }

            if (dict.Count > 0)
            {
                config.AddInMemoryCollection(dict);
            }
            break;
        }
    }
}

