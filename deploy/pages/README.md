# Cloudflare Pages — the HMI (page)

Cloudflare Pages serves the built React HMI at your public domain
(e.g. `https://senecasim.example.com`). The Worker (`deploy/worker`) intercepts
`/api/*` and `/ws` on that same domain and proxies them to the backend, so the
HMI talks to a same-origin API with no CORS and no exposed tunnel URL.

## Option A — Git integration (recommended)

Cloudflare dashboard → **Workers & Pages → Create → Pages → Connect to Git**,
select this repo, then set:

| Setting | Value |
|---|---|
| Framework preset | None (Vite) |
| Build command | `cd frontend && npm ci && npm run build` |
| Build output directory | `frontend/dist` |
| Root directory | `/` (repo root) |

Then add your custom domain (`senecasim.example.com`) under the Pages project's
**Custom domains**. Every push rebuilds the HMI.

### Environment variables (optional)

By default the HMI uses **same-origin** `/api` and `/ws` — correct when the
Worker route is on the same domain (Option A above). Only if you serve the HMI
on a *different* origin than the API, set build-time vars in Pages:

```
VITE_API_BASE = https://api-senecasim.example.com
VITE_WS_BASE  = wss://api-senecasim.example.com
```

## Option B — Direct upload (CLI)

```bash
cd frontend && npm ci && npm run build
npx wrangler pages deploy dist --project-name senecasim-hmi
```

## Order of operations

1. `docker compose up -d --build` (backend + cloudflared) and confirm the tunnel
   hostname (`api-senecasim.example.com`) returns `{"status":"ok"}` at `/api/health`.
2. `cd deploy/worker && npx wrangler deploy` (sets the `/api` + `/ws` routes).
3. Deploy Pages (Option A or B) and attach the custom domain.
4. Open `https://senecasim.example.com` — the safety banner and live values load
   over the Worker-proxied WebSocket.
