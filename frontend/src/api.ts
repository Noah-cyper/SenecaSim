import type { DeviceInstance, Sensor, Snapshot } from "./types";

// Same-origin by default (works behind the Cloudflare Worker route that proxies
// /api and /ws to the backend). Override at build time with VITE_API_BASE /
// VITE_WS_BASE to target a separate backend/tunnel origin directly.
const API_BASE = (import.meta.env.VITE_API_BASE ?? "").replace(/\/$/, "");

function url(path: string): string {
  return `${API_BASE}${path}`;
}

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
  return r.json() as Promise<T>;
}

function post(path: string, body?: unknown) {
  return fetch(url(path), {
    method: "POST",
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  }).then(j<any>);
}

export const api = {
  project: () => fetch(url("/api/project")).then(j<any>),
  sensors: () => fetch(url("/api/sensors")).then(j<Sensor[]>),
  devices: () => fetch(url("/api/devices")).then(j<DeviceInstance[]>),
  monitor: () => fetch(url("/api/monitor")).then(j<Snapshot>),

  setValue: (id: string, value: number) => post(`/api/sensors/${id}/value`, { value }),
  setMode: (id: string, mode: string, params: Record<string, unknown> = {}) =>
    post(`/api/sensors/${id}/mode`, { mode, params }),
  setSensorFault: (id: string, fault: string) => post(`/api/sensors/${id}/fault`, { fault }),
  setDeviceFault: (id: string, fault: string) => post(`/api/devices/${id}/fault`, { fault }),
  setProjectMode: (mode: string) => post("/api/project/mode", { mode }),

  enableProtocol: (kind: string) => post(`/api/protocols/${kind}/enable`),
  disableProtocol: (kind: string) => post(`/api/protocols/${kind}/disable`),

  run: () => post("/api/run"),
  stop: () => post("/api/stop"),
};

export function openSocket(onSnapshot: (s: Snapshot) => void): WebSocket {
  const wsBase = (import.meta.env.VITE_WS_BASE ?? "").replace(/\/$/, "");
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const endpoint = wsBase ? `${wsBase}/ws` : `${proto}://${location.host}/ws`;
  const ws = new WebSocket(endpoint);
  ws.onmessage = (ev) => {
    try {
      onSnapshot(JSON.parse(ev.data));
    } catch {
      /* ignore */
    }
  };
  return ws;
}
