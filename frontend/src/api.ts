import type { DeviceInstance, Sensor, Snapshot } from "./types";

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
  return r.json() as Promise<T>;
}

export const api = {
  project: () => fetch("/api/project").then(j<any>),
  sensors: () => fetch("/api/sensors").then(j<Sensor[]>),
  devices: () => fetch("/api/devices").then(j<DeviceInstance[]>),
  monitor: () => fetch("/api/monitor").then(j<Snapshot>),

  setValue: (id: string, value: number) =>
    fetch(`/api/sensors/${id}/value`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ value }),
    }).then(j<any>),

  setMode: (id: string, mode: string, params: Record<string, unknown> = {}) =>
    fetch(`/api/sensors/${id}/mode`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode, params }),
    }).then(j<any>),

  setSensorFault: (id: string, fault: string) =>
    fetch(`/api/sensors/${id}/fault`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fault }),
    }).then(j<any>),

  setDeviceFault: (id: string, fault: string) =>
    fetch(`/api/devices/${id}/fault`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fault }),
    }).then(j<any>),

  setProjectMode: (mode: string) =>
    fetch("/api/project/mode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode }),
    }).then(j<any>),

  enableProtocol: (kind: string) =>
    fetch(`/api/protocols/${kind}/enable`, { method: "POST" }).then(j<any>),
  disableProtocol: (kind: string) =>
    fetch(`/api/protocols/${kind}/disable`, { method: "POST" }).then(j<any>),

  run: () => fetch("/api/run", { method: "POST" }).then(j<any>),
  stop: () => fetch("/api/stop", { method: "POST" }).then(j<any>),
};

export function openSocket(onSnapshot: (s: Snapshot) => void): WebSocket {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onmessage = (ev) => {
    try {
      onSnapshot(JSON.parse(ev.data));
    } catch {
      /* ignore */
    }
  };
  return ws;
}
