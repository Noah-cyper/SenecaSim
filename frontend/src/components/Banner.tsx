import type { Snapshot } from "../types";
import { api } from "../api";

export function Banner({ snap }: { snap: Snapshot | null }) {
  const mode = snap?.mode ?? "SIMULATION";
  const running = snap?.running ?? false;
  const hil = mode === "HARDWARE_IN_THE_LOOP";

  return (
    <header className={`banner ${hil ? "banner-hil" : "banner-sim"}`}>
      <div className="banner-left">
        <span className="logo">SenecaSim</span>
        <span className="mode-chip">{hil ? "⚠ HARDWARE-IN-THE-LOOP" : "SIMULATION"}</span>
        {hil && <span className="warn-text">Signals may reach REAL systems</span>}
      </div>
      <div className="banner-right">
        <span className={`run-dot ${running ? "on" : "off"}`} />
        <span className="run-label">{running ? "RUNNING" : "STOPPED"}</span>
        <button className="btn run" onClick={() => api.run()}>▷ RUN</button>
        <button className="btn stop" onClick={() => api.stop()}>◼ STOP</button>
        <button
          className="btn mode"
          onClick={() => api.setProjectMode(hil ? "SIMULATION" : "HARDWARE_IN_THE_LOOP")}
        >
          Switch to {hil ? "SIMULATION" : "HARDWARE-IN-THE-LOOP"}
        </button>
      </div>
    </header>
  );
}
