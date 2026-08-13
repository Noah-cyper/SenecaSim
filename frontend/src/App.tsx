import { useEffect, useState } from "react";
import { api, openSocket } from "./api";
import type { DeviceInstance, Sensor, Snapshot } from "./types";
import { Banner } from "./components/Banner";
import { SignalMonitor } from "./components/SignalMonitor";
import { Topology } from "./components/Topology";
import { Parameters } from "./components/Parameters";
import { ProtocolPanel } from "./components/ProtocolPanel";

export function App() {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [sensors, setSensors] = useState<Sensor[]>([]);
  const [devices, setDevices] = useState<DeviceInstance[]>([]);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    api.sensors().then(setSensors).catch(() => {});
    api.devices().then(setDevices).catch(() => {});
    api.monitor().then(setSnap).catch(() => {});

    const ws = openSocket((s) => {
      setSnap(s);
      setConnected(true);
    });
    ws.onclose = () => setConnected(false);
    ws.onerror = () => setConnected(false);
    return () => ws.close();
  }, []);

  const samples = snap?.samples ?? [];
  const protocols = snap?.protocols ?? [];

  return (
    <div className="app">
      <Banner snap={snap} />
      {!connected && <div className="disconnected-bar">Backend disconnected — start the FastAPI server (uvicorn backend.main:app).</div>}
      <main className="grid">
        <Topology sensors={sensors} devices={devices} samples={samples} liveSensors={snap?.sensors ?? []} />
        <div className="two-col">
          <Parameters sensors={sensors} devices={devices} />
          <div className="stack">
            <ProtocolPanel protocols={protocols} />
            <SignalMonitor samples={samples} />
          </div>
        </div>
      </main>
      <footer className="foot">
        SenecaSim · profile-driven virtual SENECA devices · register maps flagged
        <code> verified:false</code> until confirmed against manuals
      </footer>
    </div>
  );
}
