import { useState } from "react";
import type { DeviceInstance, Sensor } from "../types";
import { api } from "../api";

const MODES = ["manual", "slider", "ramp", "sine", "random", "external"];
const SENSOR_FAULTS = ["normal", "disconnected", "zero", "under_range", "over_range", "short_circuit"];
const DEVICE_FAULTS = ["normal", "device_offline", "comm_loss", "power_failure"];

export function Parameters({
  sensors,
  devices,
}: {
  sensors: Sensor[];
  devices: DeviceInstance[];
}) {
  return (
    <section className="panel">
      <h2>Parameters &amp; Signal Control</h2>
      {sensors.map((s) => (
        <SensorControl key={s.id} sensor={s} />
      ))}
      <h3>Devices</h3>
      {devices.map((d) => (
        <div className="device-ctl" key={d.id}>
          <span className="device-name">{d.name} <span className="muted">({d.profile_ref})</span></span>
          <label>
            Fault:
            <select defaultValue="normal" onChange={(e) => api.setDeviceFault(d.id, e.target.value)}>
              {DEVICE_FAULTS.map((f) => (
                <option key={f} value={f}>{f}</option>
              ))}
            </select>
          </label>
        </div>
      ))}
    </section>
  );
}

function SensorControl({ sensor }: { sensor: Sensor }) {
  const [value, setValue] = useState(sensor.value);
  const [mode, setMode] = useState(sensor.mode);

  const onSlide = (v: number) => {
    setValue(v);
    api.setValue(sensor.id, v);
  };

  return (
    <div className="sensor-ctl">
      <div className="sensor-head">
        <strong>{sensor.name}</strong>
        <span className="muted">{sensor.quantity} · {sensor.signal_type} · {sensor.eng_min}–{sensor.eng_max} {sensor.eng_unit}</span>
      </div>
      <div className="row">
        <label>
          Mode:
          <select
            value={mode}
            onChange={(e) => {
              setMode(e.target.value);
              const params =
                e.target.value === "ramp"
                  ? { start: sensor.eng_min, end: sensor.eng_max, duration_s: 10 }
                  : e.target.value === "sine"
                  ? { min: sensor.eng_min, max: sensor.eng_max, period_s: 10 }
                  : {};
              api.setMode(sensor.id, e.target.value, params);
            }}
          >
            {MODES.map((m) => (
              <option key={m} value={m}>{m}</option>
            ))}
          </select>
        </label>
        <label>
          Fault:
          <select defaultValue="normal" onChange={(e) => api.setSensorFault(sensor.id, e.target.value)}>
            {SENSOR_FAULTS.map((f) => (
              <option key={f} value={f}>{f}</option>
            ))}
          </select>
        </label>
      </div>
      <div className="row slider-row">
        <input
          type="range"
          min={sensor.eng_min}
          max={sensor.eng_max}
          step={(sensor.eng_max - sensor.eng_min) / 1000}
          value={value}
          disabled={mode !== "manual" && mode !== "slider"}
          onChange={(e) => onSlide(parseFloat(e.target.value))}
        />
        <span className="slider-value mono">
          {value.toFixed(2)} {sensor.eng_unit}
        </span>
      </div>
    </div>
  );
}
