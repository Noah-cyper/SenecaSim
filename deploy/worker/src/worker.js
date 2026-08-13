/**
 * SenecaSim edge proxy Worker.
 *
 * Deployed on Worker Routes that match only  /api/*  and  /ws  on the public
 * HMI domain. Everything else on that domain is served by Cloudflare Pages.
 * This Worker forwards those requests to the backend origin (published by the
 * Cloudflare Tunnel), including WebSocket upgrades for the live /ws feed.
 *
 * Configure BACKEND_ORIGIN in wrangler.toml (e.g. https://api-senecasim.example.com).
 */
export default {
  async fetch(request, env) {
    const backend = env.BACKEND_ORIGIN;
    if (!backend) {
      return new Response("BACKEND_ORIGIN not configured", { status: 500 });
    }

    const incoming = new URL(request.url);
    const origin = new URL(backend);
    const target = new URL(incoming.pathname + incoming.search, origin);

    // Preserve method, headers and body; pass through WebSocket upgrades.
    const proxied = new Request(target.toString(), request);
    // Keep the original host visible to the backend for logging/CORS if needed.
    proxied.headers.set("X-Forwarded-Host", incoming.host);
    proxied.headers.set("X-Forwarded-Proto", incoming.protocol.replace(":", ""));

    return fetch(proxied);
  },
};
