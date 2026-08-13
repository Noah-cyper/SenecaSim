import type { ProtocolStatus } from "../types";
import { api } from "../api";

export function ProtocolPanel({ protocols }: { protocols: ProtocolStatus[] }) {
  return (
    <section className="panel">
      <h2>Protocols <span className="muted">(external comms — off by default)</span></h2>
      <div className="proto-grid">
        {protocols.map((p) => (
          <div className={`proto-card ${p.running ? "on" : "off"}`} key={p.kind}>
            <div className="proto-head">
              <strong>{p.kind}</strong>
              <span className={`dot ${p.running ? "on" : "off"}`} />
            </div>
            <div className="proto-detail mono">{p.detail}</div>
            <button
              className="btn small"
              onClick={() => (p.running ? api.disableProtocol(p.kind) : api.enableProtocol(p.kind))}
            >
              {p.running ? "Disable" : "Enable"}
            </button>
          </div>
        ))}
        {protocols.length === 0 && <div className="empty">No protocol adapters configured.</div>}
      </div>
    </section>
  );
}
