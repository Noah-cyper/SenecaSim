"""Simulation loop and engine state.

SimulationEngine owns the live project state and runs the fixed-tick loop that
makes a slider move appear at the real PLC. It is fully importable and testable
without the UI or the web server.

Tick order (spec 7.6):
  1) signal-mode update  -> 2) fault override  -> 3) device raw+status
  -> 4) protocol update  -> 5) publish snapshot
"""
from __future__ import annotations

import asyncio
import time
from typing import Callable, Optional

from core.device_engine.device import build_channel_config, compute_sample
from core.device_engine.profiles import find_profile, load_profile
from core.models import (
    ChannelConfig,
    FaultState,
    Project,
    ProjectMode,
    Sample,
    Sensor,
    SignalMode,
)
from core.protocol_engine import ProtocolManager
from core.scenario_engine import ScenarioRunner
from core.signal_engine import update_sensor_value

TICK_S = 0.02  # 20 ms


class SimulationEngine:
    def __init__(self, tick_s: float = TICK_S) -> None:
        self.tick_s = tick_s
        self.project = Project()
        self.protocols = ProtocolManager()

        self._channel_cfgs: dict[tuple[str, str], ChannelConfig] = {}
        self._device_slave: dict[str, int] = {}
        self._device_fault: dict[str, FaultState] = {}
        self._sensors: dict[str, Sensor] = {}
        self._scenario_runners: dict[str, ScenarioRunner] = {}
        # connection map: (device_id, channel_id) -> sensor_id
        self._channel_source: dict[tuple[str, str], str] = {}

        self._latest: dict[tuple[str, str], Sample] = {}
        self._start_time = time.monotonic()
        self._sensor_start: dict[str, float] = {}
        # EXTERNAL (real-signal) tracking: last ingest time + sensors we forced
        # into comm_loss because their real signal went stale.
        self._sensor_last_ingest: dict[str, float] = {}
        self._stale_faulted: set[str] = set()
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._snapshot_cb: Optional[Callable[[list[Sample]], None]] = None

    # ------------------------------------------------------------------ #
    # Project loading
    # ------------------------------------------------------------------ #
    def load_project(self, project: Project,
                     profile_paths: Optional[dict[str, str]] = None) -> None:
        """Rebuild engine state from a Project.

        profile_paths maps profile_ref -> explicit JSON path (optional; otherwise
        the profile is resolved by model name from devices/).
        """
        self.project = project
        self._channel_cfgs.clear()
        self._device_slave.clear()
        self._device_fault.clear()
        self._channel_source.clear()
        self._sensors = {s.id: s for s in project.sensors}
        self._scenario_runners = {
            sc.sensor_id: ScenarioRunner(sc) for sc in project.scenarios
        }
        now = time.monotonic()
        self._sensor_start = {s.id: now for s in project.sensors}
        self._sensor_last_ingest = {s.id: now for s in project.sensors}
        self._stale_faulted.clear()

        for dev in project.devices:
            self._device_slave[dev.id] = dev.slave_id
            self._device_fault[dev.id] = dev.fault
            profile = None
            if profile_paths and dev.profile_ref in profile_paths:
                profile = load_profile(profile_paths[dev.profile_ref])
            else:
                model = dev.profile_ref.split("/")[-1]
                profile = find_profile(model)
            if profile is None:
                raise ValueError(f"Profile not found for device {dev.id} ({dev.profile_ref})")

            # index profile channels by id for override merge
            prof_channels = {c["id"]: c for c in profile.get("channels", [])}
            # if the instance lists channels, use them as overrides; else all
            inst_channels = dev.channels or [
                None for _ in prof_channels  # placeholder; handled below
            ]
            if dev.channels:
                for cc in dev.channels:
                    base = prof_channels.get(cc.channel_id)
                    cfg = build_channel_config(base) if base else cc
                    cfg = self._merge_override(cfg, cc)
                    self._channel_cfgs[(dev.id, cfg.channel_id)] = cfg
                    if cc.source_sensor_id:
                        self._channel_source[(dev.id, cfg.channel_id)] = cc.source_sensor_id
            else:
                for cid, ch in prof_channels.items():
                    cfg = build_channel_config(ch)
                    self._channel_cfgs[(dev.id, cid)] = cfg

        # connection map from explicit connections
        for conn in project.connections:
            self._channel_source[(conn.device_id, conn.channel_id)] = conn.sensor_id

    @staticmethod
    def _merge_override(base: ChannelConfig, override: ChannelConfig) -> ChannelConfig:
        """Apply non-default user overrides (eng range, signal type, source)."""
        data = base.model_dump()
        ov = override.model_dump()
        # only override fields the user meaningfully set
        for key in ("signal_type", "source_sensor_id", "alarm_lo", "alarm_hi"):
            if ov.get(key) not in (None, "", "4-20mA") or key == "signal_type":
                if ov.get(key) is not None:
                    data[key] = ov[key]
        if override.eng_range and (override.eng_range.min or override.eng_range.max):
            data["eng_range"] = ov["eng_range"]
        return ChannelConfig(**data)

    # ------------------------------------------------------------------ #
    # Sensor helpers
    # ------------------------------------------------------------------ #
    def set_sensor_value(self, sensor_id: str, value: float) -> None:
        s = self._sensors.get(sensor_id)
        if s:
            s.value = value

    def set_sensor_mode(self, sensor_id: str, mode: SignalMode,
                        params: Optional[dict] = None) -> None:
        s = self._sensors.get(sensor_id)
        if s:
            s.mode = mode
            if params is not None:
                s.mode_params = params
            if mode == SignalMode.EXTERNAL:
                s.source = "external"
                self._sensor_last_ingest[sensor_id] = time.monotonic()
            self._sensor_start[sensor_id] = time.monotonic()

    def ingest(self, sensor_id: str, value: float) -> bool:
        """Feed a REAL field reading into a sensor (edge agent -> HMI).

        Sets the sensor to EXTERNAL/real source, records the arrival time (for
        staleness detection) and clears any comm_loss we injected because the
        signal had previously gone stale. Returns False if the sensor is unknown.
        """
        s = self._sensors.get(sensor_id)
        if not s:
            return False
        s.value = value
        s.source = "external"
        if s.mode != SignalMode.EXTERNAL:
            s.mode = SignalMode.EXTERNAL
        self._sensor_last_ingest[sensor_id] = time.monotonic()
        if sensor_id in self._stale_faulted:
            self._stale_faulted.discard(sensor_id)
            if s.fault == FaultState.COMM_LOSS:
                s.fault = FaultState.NORMAL
        return True

    def set_sensor_fault(self, sensor_id: str, fault: FaultState) -> None:
        s = self._sensors.get(sensor_id)
        if s:
            s.fault = fault

    def set_device_fault(self, device_id: str, fault: FaultState) -> None:
        if device_id in self._device_fault:
            self._device_fault[device_id] = fault

    # ------------------------------------------------------------------ #
    # Tick
    # ------------------------------------------------------------------ #
    def tick(self) -> list[Sample]:
        now = time.monotonic()

        # 1) signal-mode update for each sensor
        for sid, sensor in self._sensors.items():
            if sensor.mode == SignalMode.SCENARIO and sid in self._scenario_runners:
                elapsed = now - self._sensor_start.get(sid, now)
                sensor.value = self._scenario_runners[sid].value_at(elapsed)
            else:
                elapsed = now - self._sensor_start.get(sid, now)
                sensor.value = update_sensor_value(sensor, elapsed)

            # Real-signal staleness: an EXTERNAL sensor whose reading stops
            # arriving becomes comm_loss, so the HMI and any PLC see a real
            # dead-signal fault instead of a frozen last value.
            if sensor.mode == SignalMode.EXTERNAL and sensor.stale_after_s > 0:
                age = now - self._sensor_last_ingest.get(sid, now)
                if age > sensor.stale_after_s and sensor.fault == FaultState.NORMAL:
                    sensor.fault = FaultState.COMM_LOSS
                    self._stale_faulted.add(sid)

        samples: list[Sample] = []
        for (dev_id, ch_id), cfg in self._channel_cfgs.items():
            sensor_id = self._channel_source.get((dev_id, ch_id))
            sensor = self._sensors.get(sensor_id) if sensor_id else None
            eng_value = sensor.value if sensor else 0.0

            # 2) fault override: device-level fault wins over sensor fault
            dev_fault = self._device_fault.get(dev_id, FaultState.NORMAL)
            if dev_fault != FaultState.NORMAL:
                fault = dev_fault
            elif sensor is not None:
                fault = sensor.fault
            else:
                fault = FaultState.NORMAL

            # 3) device raw + status
            sample = compute_sample(
                cfg, eng_value, fault,
                device_id=dev_id, slave_id=self._device_slave.get(dev_id, 1),
            )
            self._latest[(dev_id, ch_id)] = sample
            samples.append(sample)

            # 4) protocol update (only running/enabled adapters receive it)
            self.protocols.update(sample)

        # 5) publish snapshot
        if self._snapshot_cb:
            self._snapshot_cb(samples)
        return samples

    # ------------------------------------------------------------------ #
    # Async loop
    # ------------------------------------------------------------------ #
    def set_snapshot_callback(self, cb: Callable[[list[Sample]], None]) -> None:
        self._snapshot_cb = cb

    async def run(self) -> None:
        self._running = True
        self._start_time = time.monotonic()
        while self._running:
            t0 = time.monotonic()
            self.tick()
            dt = time.monotonic() - t0
            await asyncio.sleep(max(0.0, self.tick_s - dt))

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.run())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=1.0)
            except (asyncio.TimeoutError, asyncio.CancelledError, Exception):
                self._task.cancel()
        self._task = None

    def latest_samples(self) -> list[Sample]:
        return list(self._latest.values())

    def is_running(self) -> bool:
        return self._running
