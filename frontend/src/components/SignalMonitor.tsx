import type { Sample } from "../types";

export function SignalMonitor({ samples }: { samples: Sample[] }) {
  return (
    <section className="panel">
      <h2>Signal Monitor</h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Device</th>
              <th>Channel</th>
              <th>Engineering</th>
              <th>Physical</th>
              <th>Raw</th>
              <th>Register</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {samples.map((s) => (
              <tr key={`${s.device_id}.${s.channel_id}`} className={`row-${s.status.toLowerCase()}`}>
                <td>{s.device_id}</td>
                <td>{s.channel_id}</td>
                <td>{s.eng_value.toFixed(3)} {s.eng_unit}</td>
                <td>{s.physical_value.toFixed(3)} {s.physical_unit}</td>
                <td className="mono">{s.raw_value}</td>
                <td className="mono">{s.register ?? "—"}</td>
                <td>
                  <span className={`status-chip ${s.status.toLowerCase()}`}>
                    {s.status}
                  </span>
                  {!s.responsive && <span className="offline-chip">OFFLINE</span>}
                </td>
              </tr>
            ))}
            {samples.length === 0 && (
              <tr><td colSpan={7} className="empty">No live channels yet…</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
