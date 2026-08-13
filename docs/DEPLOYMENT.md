# SenecaSim — Web Deployment (Docker + Cloudflare)

Publish the HMI to the web with the standard stack:
**Docker backend → Cloudflare Tunnel → Cloudflare Worker (proxy) + Cloudflare Pages (HMI).**

```
                 ┌─────────────────────── Cloudflare edge ───────────────────────┐
Browser ──HTTPS──▶  Pages  (HMI static assets)  ── senecasim.example.com          │
   │             │     └── /api/*, /ws ─▶ Worker (proxy) ─┐                        │
   │  WSS /ws    │                                        │                        │
   └─────────────┼────────────────────────────────────────┼────────────────────── ┘
                 │                                         ▼
                 │                          Cloudflare Tunnel (cloudflared)
                 │                                         │  (no inbound ports)
                 ▼                                         ▼
        api-senecasim.example.com ───────────▶  Docker: backend (FastAPI + engine
                                                 + real Modbus TCP server :5020)
```

- **backend** — the Docker container (`Dockerfile`): FastAPI REST + WebSocket,
  the simulation engine, and the real Modbus TCP server. Serves the built HMI too.
- **page** — Cloudflare Pages hosts the React HMI (`deploy/pages/README.md`).
- **worker** — Cloudflare Worker proxies `/api` + `/ws` to the backend
  (`deploy/worker/`), so the HMI is same-origin.
- **tunnel** — `cloudflared` publishes the backend without opening ports.

## Prerequisites

- A domain onboarded to Cloudflare (a zone), e.g. `example.com`.
- Docker + Docker Compose on the host that runs the backend.
- `npm`/`npx` for `wrangler` (the Worker + optional Pages CLI).

## 1. Backend + tunnel (Docker)

```bash
cp .env.example .env
# In Cloudflare Zero Trust → Networks → Tunnels → create a tunnel, copy its token:
#   TUNNEL_TOKEN=...   (put it in .env)
docker compose up -d --build
```

In the tunnel's dashboard config, add a **public hostname**:
`api-senecasim.example.com` → `http://backend:8000`. Verify:

```bash
curl https://api-senecasim.example.com/api/health   # {"status":"ok",...}
```

(Prefer an in-repo config file instead of the dashboard? See
`deploy/cloudflared/config.example.yml`.)

## 2. Worker (edge proxy)

Edit `deploy/worker/wrangler.toml` — set your `routes` domain and
`BACKEND_ORIGIN = https://api-senecasim.example.com`, then:

```bash
cd deploy/worker
npx wrangler deploy
```

## 3. Pages (HMI)

Follow `deploy/pages/README.md` (Git integration or `wrangler pages deploy`).
Build command `cd frontend && npm ci && npm run build`, output `frontend/dist`,
custom domain `senecasim.example.com`.

Open `https://senecasim.example.com` — the SIMULATION / HARDWARE-IN-THE-LOOP
banner and live register values load over the Worker-proxied WebSocket.

## Modbus TCP over the internet (important)

Cloudflare's HTTP proxy carries the **HMI** (HTTP + WebSocket) only. The Modbus
server is **raw TCP** and cannot be reached through the Worker/Pages HTTP layer.
For a real external PLC to read registers over the internet, choose one:

- **Keep Modbus on the LAN** (recommended): the container publishes `:5020`;
  local PLCs/clients connect directly. The web HMI still works globally.
- **Cloudflare Tunnel TCP route** + on the PLC/client side run
  `cloudflared access tcp --hostname modbus-senecasim.example.com --url localhost:5020`
  (see the commented rule in `deploy/cloudflared/config.example.yml`).
- **Cloudflare Spectrum** (paid) to expose the TCP port on an edge address.

## Security notes

- External comms are **off by default**; the Modbus server only starts when
  enabled in the HMI. HARDWARE-IN-THE-LOOP mode is shown in the banner.
- The HMI has no built-in auth. Before exposing it publicly, put **Cloudflare
  Access** (Zero Trust) in front of the Pages domain and the Worker routes, or
  restrict by IP. Anyone who can reach the HMI can enable protocols and inject
  faults.
- Never commit `.env`, tunnel tokens, or `*.json` tunnel credentials.
