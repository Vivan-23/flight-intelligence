# Flight Intelligence

Flight Intelligence is a simulated air-traffic operations platform centred on India. It combines scheduled flights, ML-assisted trajectory generation, a live map, a backend data pipeline, and operational controls for delays, cancellations and weather events.

Every position, schedule, weather condition and disruption is synthetic. The project is a full-stack systems and simulation project, not a real-world flight-tracking service.

## Current release

The current runnable release is [`v3`](https://github.com/Vivan-23/flight-intelligence/tree/v3).

```powershell
git clone --branch v3 https://github.com/Vivan-23/flight-intelligence.git
cd flight-intelligence
docker compose up -d --build
```

## What it demonstrates

- A live India-first map with domestic and India-connected international traffic.
- Scheduled aircraft trajectories generated at 10 simulated seconds per real second.
- Python simulation worker, RabbitMQ messaging, ASP.NET Core API, PostgreSQL persistence, SignalR updates, and React/Leaflet frontend.
- Operational controls for additional flights, delays, cancellations, airport weather and target airborne traffic.
- NGINX HTTPS gateway with rate limiting and WebSocket support.
- Prometheus API metrics and a preconfigured Grafana dashboard.

## Architecture

```text
Python simulation worker
          |
          v
       RabbitMQ
          |
          v
ASP.NET Core API + PostgreSQL
          |
          v
SignalR + REST endpoints
          |
          v
React / TypeScript / Leaflet map
```

## Versions

| Version | Purpose |
| --- | --- |
| [`v1`](https://github.com/Vivan-23/flight-intelligence/tree/v1) | Original baseline. |
| [`v2`](https://github.com/Vivan-23/flight-intelligence/tree/v2) | Traffic-control and resilient-recovery milestone. |
| [`v3`](https://github.com/Vivan-23/flight-intelligence/tree/v3) | Current release: gateway, mapping fixes, observability, and the latest simulation stack. |

`main` intentionally contains only this landing page and the license. Clone a version branch to access and run the source code.

## License

Released under the [MIT License](LICENSE).
