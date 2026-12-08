# Frontend

The React application displays simulated flights on a Leaflet map. It gets flight data through the ASP.NET Core API and receives updates through SignalR.

## Development

Start the API on port 8080, then run the following from this directory with Node.js 22.

```sh
npm ci
npm run dev
```

Open `http://localhost:5173`. Set `VITE_API_BASE_URL` in `.env.local` to use a different API address. The API must allow the frontend origin.

Use `npm run build` to build the production application and `npm test` to run the frontend tests. See the [project setup guide](../README.md) for Docker startup.
