import type { ProtocolStatus } from "../types";
import { api } from "../api";

const LABELS: Record<string, string> = {
  modbus_tcp: "Ethernet · Modbus TCP",
  modbus_rtu: "RS485 · Modbus RTU",
  mqtt: "Ethernet · MQTT",
  opcua: "Ethernet · OPC UA",
};

export function ProtocolPanel({ protocols }: { protocols: ProtocolStatus[] }) {
  return (
    <section className="panel">
      <h2>
        Connection Endpoints <span className="muted">(SCADA-facing ports — arm, then point your SCADA here)</span>
      </h2>
      <div className="ep-list">
        {protocols.map((p) => {
          const addr = (p.extra?.address as string) ?? p.detail;
          const transport = (p.extra?.transport as string) ?? "";
          const hint = (p.extra?.hint as string) ?? "";
          const units = p.extra?.unit_ids as number[] | undefined;
          return (
            <div className={`ep-card ${p.running ? "armed" : "idle"}`} key={p.kind}>
              <div className="ep-head">
                <div>
                  <span className="ep-name">{LABELS[p.kind] ?? p.kind}</span>
                  {transport && <span className="ep-transport">{transport}</span>}
                </div>
                <span className={`ep-state ${p.running ? "on" : "off"}`}>
                  {p.running ? "● LISTENING" : "○ READY (off)"}
                </span>
              </div>

              <div className="ep-addr mono" title="Connection address for your SCADA">
                {addr}
                {units && units.length > 0 && <span className="ep-units"> · unit {units.join(",")}</span>}
              </div>

              <div className="ep-foot">
                <span className="ep-clients">
                  {p.running ? `${p.clients} client${p.clients === 1 ? "" : "s"} connected` : "not armed"}
                </span>
                <button
                  className={`btn small ${p.running ? "stop" : "run"}`}
                  onClick={() => (p.running ? api.disableProtocol(p.kind) : api.enableProtocol(p.kind))}
                >
                  {p.running ? "Disarm" : "Arm / Connect"}
                </button>
              </div>
              {hint && <div className="ep-hint">{hint}</div>}
            </div>
          );
        })}
        {protocols.length === 0 && <div className="empty">No endpoints configured.</div>}
      </div>
    </section>
  );
}
