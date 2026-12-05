# NGINX gateway

The `gateway` Compose service is the only public entry point for the app.

- Port 80 redirects to HTTPS.
- Port 443 serves the React map and proxies `/api`, `/swagger`, `/health`, and
  the SignalR `/hubs` endpoint.
- API requests are limited to 30 requests per second per client IP (with a
  burst of 60). Excess requests receive HTTP 429.
- SignalR connection negotiation is limited separately, while established
  WebSocket connections remain long-lived.

## Local use

Open `https://localhost`. The first gateway start generates a self-signed
certificate in `nginx/certs/`, so the browser will show a certificate warning.
That warning is expected for localhost and must not be used as a public
certificate.

## Public deployment

1. Point a DNS record at the host.
2. Set `GATEWAY_SERVER_NAME` in `.env` to that DNS name.
3. Obtain a certificate from a trusted issuer such as Let's Encrypt.
4. Place the certificate chain in `nginx/certs/tls.crt` and its private key in
   `nginx/certs/tls.key` on the host.
5. Restart only the gateway: `docker compose up -d --build gateway`.

The certificate directory is ignored by Git. Never commit `tls.key`.
