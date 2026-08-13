export interface Sample {
  device_id: string;
  channel_id: string;
  eng_value: number;
  eng_unit: string;
  physical_value: number;
  physical_unit: string;
  raw_value: number;
  register: number | null;
  register_table: string;
  slave_id: number;
  status: "NORMAL" | "ALARM" | "FAULT";
  fault: string;
  responsive: boolean;
  timestamp: number;
}

export interface ProtocolStatus {
  kind: string;
  running: boolean;
  enabled: boolean;
  detail: string;
  clients: number;
  extra: Record<string, unknown>;
}

export interface SnapshotSensor {
  id: string;
  name: string;
  value: number;
  mode: string;
  fault: string;
  source: "virtual" | "external";
  eng_unit: string;
}

export interface Snapshot {
  type: string;
  mode: "SIMULATION" | "HARDWARE_IN_THE_LOOP";
  running: boolean;
  samples: Sample[];
  sensors: SnapshotSensor[];
  protocols: ProtocolStatus[];
}

export interface Sensor {
  id: string;
  name: string;
  quantity: string;
  eng_unit: string;
  eng_min: number;
  eng_max: number;
  signal_type: string;
  mode: string;
  value: number;
  fault: string;
}

export interface DeviceInstance {
  id: string;
  profile_ref: string;
  name: string;
  slave_id: number;
  channels: { channel_id: string; register: number | null }[];
  fault: string;
}
