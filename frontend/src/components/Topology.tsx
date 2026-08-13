import type { DeviceInstance, Sample, Sensor } from "../types";

export function Topology({
  sensors,
  devices,
  samples,
}: {
  sensors: Sensor[];
  devices: DeviceInstance[];
  samples: Sample[];
}) {
  const sampleFor = (dev: string, ch: string) =>
    samples.find((s) => s.device_id === dev && s.channel_id === ch);

  return (
    <section className="panel">
      <h2>System Topology</h2>
      <div className="topo">
        {devices.map((dev) =>
          dev.channels.map((ch) => {
            const s = sampleFor(dev.id, ch.channel_id);
            const sensor = sensors[0]; // MVP: single chain; extend per connection
            return (
              <div className="chain" key={`${dev.id}.${ch.channel_id}`}>
                <div className="node sensor">
                  <div className="node-title">Virtual Sensor</div>
                  <div className="node-body">{sensor?.name ?? "—"}</div>
                  <div className="node-sub">
                    {s ? `${s.eng_value.toFixed(2)} ${s.eng_unit}` : ""}
                  </div>
                </div>
                <div className="arrow">→</div>
                <div className="node device">
                  <div className="node-title">{dev.name}</div>
                  <div className="node-body">{ch.channel_id}</div>
                  <div className="node-sub">
                    {s ? `${s.physical_value.toFixed(2)} ${s.physical_unit}` : ""}
                  </div>
                </div>
                <div className="arrow">→</div>
                <div className={`node register ${s && !s.responsive ? "faulted" : ""}`}>
                  <div className="node-title">Modbus reg</div>
                  <div className="node-body mono">{s?.register ?? ch.register ?? "—"}</div>
                  <div className="node-sub mono">{s ? s.raw_value : ""}</div>
                </div>
                <div className="arrow">→</div>
                <div className="node plc">
                  <div className="node-title">External PLC</div>
                  <div className="node-body">reads live</div>
                  <div className="node-sub">slave {dev.slave_id}</div>
                </div>
              </div>
            );
          })
        )}
      </div>
    </section>
  );
}
