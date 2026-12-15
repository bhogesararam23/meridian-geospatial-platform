# Public TLS profile (GEO-0010 / #20)

The default `docker-compose.deploy.yml` stack publishes **HTTP** on the host
(`web` → nginx on port 80 inside the container). That is appropriate for
loopback development. For a public hostname you MUST terminate TLS in front of
the compose origin and forward to `web:80` on the internal network.

Certificates are **not** committed to this repository. Use ACME (Let's Encrypt
or your CA) on the terminating proxy. After TLS is live, set
`MERIDIAN_TRUST_PROXY=1` on the gateway and add your public `https://` origin
to `MERIDIAN_CORS_ORIGINS` and browser-key `allowed_origins`.

Evidence of a working handshake (not config files alone) can be collected with
`python scripts/tls_deploy_probe.py --url https://your.host/healthz`.

## Supported pattern: Caddy (recommended)

[Caddy](https://caddyserver.com/) obtains and renews certificates automatically.

```caddyfile
# /etc/caddy/Caddyfile — replace maps.example.com
maps.example.com {
    encode gzip zstd
    header {
        Strict-Transport-Security "max-age=31536000; includeSubDomains"
        -Server
    }
    reverse_proxy web:8080
}
```

Run Caddy on the same Docker host as the stack, or on a small VM in front of it:

1. `docker compose -f docker-compose.deploy.yml up -d` (bind `web` to
   `127.0.0.1:${MERIDIAN_WEB_PORT}:80` if Caddy owns the public 443).
2. Point DNS `A`/`AAAA` at the host running Caddy.
3. Start Caddy with the snippet above (`web:8080` is the **host-published**
   port, not the in-compose service name, when Caddy runs outside compose).

## Alternative: nginx + ACME (certbot)

Use a standalone nginx or `nginx-proxy` + `acme-companion` container. Forward
`https://$host` → `http://127.0.0.1:8080` (or the compose `web` service on the
`meridian` network). Keep `deploy/nginx.conf` for app routing, rate limits, and
security headers on the origin; the outer nginx adds HSTS and certificate
management only.

Example outer server block (after certbot):

```nginx
server {
    listen 443 ssl http2;
    server_name maps.example.com;
    ssl_certificate     /etc/letsencrypt/live/maps.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/maps.example.com/privkey.pem;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
    }
}
server {
    listen 80;
    server_name maps.example.com;
    return 301 https://$host$request_uri;
}
```

## Trust chain

- **Caddy or outer nginx** is the public edge: it sets `X-Forwarded-For` and
  `X-Forwarded-Proto`.
- **Inner nginx** (`deploy/nginx.conf`) forwards `$remote_addr` only — it does
  not append client-supplied `X-Forwarded-For` values from the Internet.
- The **gateway** honours `X-Forwarded-For` only when
  `MERIDIAN_TRUST_PROXY=1` (see `docs/architecture/PUBLIC_API.md`).