"""Real-signal ingest: external readings reach the engine/HMI, staleness faults."""
import time

import pytest
from fastapi.testclient import TestClient

from backend import main
from core.example_project import build_mvp_project
from core.models import FaultState, SignalMode
from core.sim_loop import SimulationEngine


def test_ingest_sets_external_value_and_register():
    eng = SimulationEngine(tick_s=0.02)
    eng.load_project(build_mvp_project(port=5099, enabled=False))

    ok = eng.ingest("sensor_pressure", 6.5)   # a REAL reading of 6.5 bar
    assert ok
    s = next(x for x in eng.project.sensors if x.id == "sensor_pressure")
    assert s.mode == SignalMode.EXTERNAL
    assert s.source == "external"

    samples = eng.tick()
    ai1 = next(x for x in samples if x.channel_id == "AI1")
    assert ai1.raw_value == 14400          # 6.5 bar -> 14.40 mA -> 14400


def test_ingest_unknown_sensor_returns_false():
    eng = SimulationEngine()
    eng.load_project(build_mvp_project(port=5098, enabled=False))
    assert eng.ingest("nope", 1.0) is False


def test_staleness_marks_comm_loss_and_recovers():
    eng = SimulationEngine()
    eng.load_project(build_mvp_project(port=5097, enabled=False))
    s = next(x for x in eng.project.sensors if x.id == "sensor_pressure")
    s.stale_after_s = 0.05

    eng.ingest("sensor_pressure", 6.5)
    eng.tick()
    assert s.fault == FaultState.NORMAL

    time.sleep(0.08)                        # let the reading go stale
    eng.tick()
    assert s.fault == FaultState.COMM_LOSS  # dead real signal -> comm_loss

    eng.ingest("sensor_pressure", 7.0)      # fresh reading arrives
    eng.tick()
    assert s.fault == FaultState.NORMAL     # auto-recovered


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


def test_ingest_endpoint_updates_monitor(client):
    r = client.post("/api/ingest", json={"readings": [{"sensor_id": "sensor_pressure", "value": 8.0}]})
    assert r.status_code == 200
    assert r.json()["accepted"] == ["sensor_pressure"]
    time.sleep(0.1)
    mon = client.get("/api/monitor").json()
    ai1 = next(s for s in mon["samples"] if s["channel_id"] == "AI1")
    assert ai1["raw_value"] == 16800        # 8.0 bar -> 16.80 mA -> 16800
    sensor = next(s for s in mon["sensors"] if s["id"] == "sensor_pressure")
    assert sensor["source"] == "external"


def test_ingest_token_enforced(client, monkeypatch):
    monkeypatch.setattr(main, "INGEST_TOKEN", "secret123")
    bad = client.post("/api/sensors/sensor_pressure/ingest", json={"value": 5.0})
    assert bad.status_code == 401
    good = client.post("/api/sensors/sensor_pressure/ingest",
                       json={"value": 5.0}, headers={"X-Ingest-Token": "secret123"})
    assert good.status_code == 200
