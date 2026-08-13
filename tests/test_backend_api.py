"""Backend REST + protocol-enable smoke test (uses FastAPI lifecycle)."""
import pytest
from fastapi.testclient import TestClient

from backend import main


@pytest.fixture
def client():
    with TestClient(main.app) as c:   # triggers startup/shutdown events
        yield c


def test_health_and_project(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"

    r = client.get("/api/project")
    proj = r.json()
    assert proj["mode"] == "SIMULATION"
    assert any(d["profile_ref"] == "SENECA/Z-8AI" for d in proj["devices"])


def test_registry_and_profiles(client):
    reg = client.get("/api/registry").json()
    assert reg["total_devices"] == 415
    profs = client.get("/api/profiles").json()
    assert "SENECA/Z-8AI" in profs and "SENECA/R-16DI-8DO" in profs


def test_protocols_off_by_default(client):
    protos = client.get("/api/protocols").json()
    # modbus_tcp adapter exists but must not be running until enabled
    tcp = next((p for p in protos if p["kind"] == "modbus_tcp"), None)
    assert tcp is not None
    assert tcp["running"] is False


def test_set_value_and_monitor(client):
    import time
    client.post("/api/sensors/sensor_pressure/mode", json={"mode": "manual", "params": {}})
    client.post("/api/sensors/sensor_pressure/value", json={"value": 6.5})
    time.sleep(0.1)   # allow the background tick loop to apply the new value
    mon = client.get("/api/monitor").json()
    ai1 = next(s for s in mon["samples"] if s["channel_id"] == "AI1")
    assert ai1["raw_value"] == 14400
    assert ai1["physical_value"] == pytest.approx(14.4)


def test_enable_disable_protocol(client):
    r = client.post("/api/protocols/modbus_tcp/enable")
    assert r.status_code == 200 and r.json()["running"] is True
    r = client.post("/api/protocols/modbus_tcp/disable")
    assert r.json()["running"] is False


def test_mode_switch(client):
    r = client.post("/api/project/mode", json={"mode": "HARDWARE_IN_THE_LOOP"})
    assert r.json()["mode"] == "HARDWARE_IN_THE_LOOP"
    client.post("/api/project/mode", json={"mode": "SIMULATION"})
