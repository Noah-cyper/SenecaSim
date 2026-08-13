"""SenecaSim backend: FastAPI REST + WebSocket over the simulation engine.

Lifecycle: on startup, load the MVP example project, start the tick loop. All
external protocol adapters stay OFF until explicitly enabled via the API/UI.
The engine is protocol-agnostic; this module only wires HTTP/WebSocket to it.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Optional shared secret for the real-signal ingest endpoints. When set (env
# SENECASIM_INGEST_TOKEN), edge agents must send it in the X-Ingest-Token header.
INGEST_TOKEN = os.environ.get("SENECASIM_INGEST_TOKEN")

from backend.runtime import Runtime
from backend.store import ProjectStore
from core.device_engine.profiles import load_all_profiles
from core.example_project import build_mvp_project
from core.models import FaultState, Project, ProjectMode, SignalMode

REPO_ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = REPO_ROOT / "docs" / "device_registry.json"

runtime = Runtime(tick_s=0.02)
store = ProjectStore()

app = FastAPI(title="SenecaSim", version="0.1.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)


# --------------------------------------------------------------------------- #
# WebSocket hub
# --------------------------------------------------------------------------- #
class Hub:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, message: dict[str, Any]) -> None:
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


hub = Hub()


def _snapshot_payload() -> dict[str, Any]:
    samples = [s.model_dump() for s in runtime.engine.latest_samples()]
    sensors = [
        {
            "id": s.id, "name": s.name, "value": s.value, "mode": s.mode.value,
            "fault": s.fault.value, "source": s.source, "eng_unit": s.eng_unit,
        }
        for s in runtime.engine.project.sensors
    ]
    return {
        "type": "snapshot",
        "mode": runtime.engine.project.mode.value,
        "running": runtime.engine.is_running(),
        "samples": samples,
        "sensors": sensors,
        "protocols": [s.__dict__ for s in runtime.engine.protocols.statuses()],
    }


async def _broadcast_loop() -> None:
    while True:
        await asyncio.sleep(0.1)   # ~10 Hz UI updates
        if hub.clients:
            with contextlib.suppress(Exception):
                await hub.broadcast(_snapshot_payload())


@app.on_event("startup")
async def _startup() -> None:
    project = store.load("mvp") or build_mvp_project(port=5020, enabled=False)
    runtime.load(project)
    runtime.start_engine()
    app.state.bcast = asyncio.create_task(_broadcast_loop())


@app.on_event("shutdown")
async def _shutdown() -> None:
    task = getattr(app.state, "bcast", None)
    if task:
        task.cancel()
    await runtime.shutdown()


# --------------------------------------------------------------------------- #
# Request models
# --------------------------------------------------------------------------- #
class ValueBody(BaseModel):
    value: float


class ModeBody(BaseModel):
    mode: str
    params: dict[str, Any] = {}


class FaultBody(BaseModel):
    fault: str


class ProjectModeBody(BaseModel):
    mode: str


class SaveBody(BaseModel):
    name: str | None = None


class IngestReading(BaseModel):
    sensor_id: str
    value: float


class IngestBatch(BaseModel):
    readings: list[IngestReading]


def _require_ingest_token(token: Optional[str]) -> None:
    if INGEST_TOKEN and token != INGEST_TOKEN:
        raise HTTPException(401, "invalid or missing X-Ingest-Token")


# --------------------------------------------------------------------------- #
# REST API
# --------------------------------------------------------------------------- #
@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "running": runtime.engine.is_running()}


@app.get("/api/project")
def get_project() -> dict[str, Any]:
    return runtime.engine.project.model_dump()


@app.post("/api/project/load")
def load_project(project: Project) -> dict[str, Any]:
    runtime.load(project)
    runtime.start_engine()
    return {"status": "loaded", "project_id": project.id}


@app.post("/api/project/mode")
def set_mode(body: ProjectModeBody) -> dict[str, Any]:
    try:
        runtime.engine.project.mode = ProjectMode(body.mode)
    except ValueError:
        raise HTTPException(400, f"invalid mode {body.mode}")
    return {"mode": runtime.engine.project.mode.value}


@app.get("/api/registry")
def registry() -> dict[str, Any]:
    return json.loads(REGISTRY_PATH.read_text())


@app.get("/api/profiles")
def profiles() -> dict[str, Any]:
    return {ref: dict(p) for ref, p in load_all_profiles().items()}


@app.get("/api/devices")
def devices() -> list[dict[str, Any]]:
    return [d.model_dump() for d in runtime.engine.project.devices]


@app.get("/api/sensors")
def sensors() -> list[dict[str, Any]]:
    return [s.model_dump() for s in runtime.engine.project.sensors]


@app.post("/api/sensors/{sensor_id}/value")
def set_sensor_value(sensor_id: str, body: ValueBody) -> dict[str, Any]:
    runtime.engine.set_sensor_value(sensor_id, body.value)
    return {"sensor": sensor_id, "value": body.value}


@app.post("/api/sensors/{sensor_id}/mode")
def set_sensor_mode(sensor_id: str, body: ModeBody) -> dict[str, Any]:
    try:
        runtime.engine.set_sensor_mode(sensor_id, SignalMode(body.mode), body.params)
    except ValueError:
        raise HTTPException(400, f"invalid mode {body.mode}")
    return {"sensor": sensor_id, "mode": body.mode}


@app.post("/api/sensors/{sensor_id}/fault")
def set_sensor_fault(sensor_id: str, body: FaultBody) -> dict[str, Any]:
    try:
        runtime.engine.set_sensor_fault(sensor_id, FaultState(body.fault))
    except ValueError:
        raise HTTPException(400, f"invalid fault {body.fault}")
    return {"sensor": sensor_id, "fault": body.fault}


@app.post("/api/devices/{device_id}/fault")
def set_device_fault(device_id: str, body: FaultBody) -> dict[str, Any]:
    try:
        runtime.engine.set_device_fault(device_id, FaultState(body.fault))
    except ValueError:
        raise HTTPException(400, f"invalid fault {body.fault}")
    return {"device": device_id, "fault": body.fault}


@app.post("/api/ingest")
def ingest_batch(body: IngestBatch,
                 x_ingest_token: Optional[str] = Header(default=None)) -> dict[str, Any]:
    """Feed REAL field readings into sensors (edge agent -> engine -> HMI).

    Each accepted reading sets its sensor to EXTERNAL/real source; the new value
    appears on the HMI (and any enabled protocol) on the next tick. Protected by
    X-Ingest-Token when SENECASIM_INGEST_TOKEN is configured.
    """
    _require_ingest_token(x_ingest_token)
    accepted, unknown = [], []
    for r in body.readings:
        (accepted if runtime.engine.ingest(r.sensor_id, r.value) else unknown).append(r.sensor_id)
    return {"accepted": accepted, "unknown": unknown}


@app.post("/api/sensors/{sensor_id}/ingest")
def ingest_one(sensor_id: str, body: ValueBody,
               x_ingest_token: Optional[str] = Header(default=None)) -> dict[str, Any]:
    _require_ingest_token(x_ingest_token)
    if not runtime.engine.ingest(sensor_id, body.value):
        raise HTTPException(404, f"unknown sensor {sensor_id}")
    return {"sensor": sensor_id, "value": body.value, "source": "external"}


@app.get("/api/monitor")
def monitor() -> dict[str, Any]:
    return _snapshot_payload()


@app.get("/api/protocols")
def protocols() -> list[dict[str, Any]]:
    return [s.__dict__ for s in runtime.engine.protocols.statuses()]


@app.post("/api/protocols/{kind}/enable")
async def enable_protocol(kind: str) -> dict[str, Any]:
    try:
        await runtime.enable_protocol(kind)
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    adapter = runtime.engine.protocols.get(kind)
    return {"kind": kind, "running": adapter.is_running() if adapter else False}


@app.post("/api/protocols/{kind}/disable")
async def disable_protocol(kind: str) -> dict[str, Any]:
    await runtime.disable_protocol(kind)
    return {"kind": kind, "running": False}


@app.post("/api/run")
def run() -> dict[str, Any]:
    runtime.start_engine()
    return {"running": True}


@app.post("/api/stop")
async def stop() -> dict[str, Any]:
    await runtime.stop_engine()
    return {"running": False}


# -- persistence ------------------------------------------------------------ #
@app.get("/api/projects")
def list_projects() -> list[dict[str, Any]]:
    return store.list()


@app.post("/api/projects/save")
def save_project(body: SaveBody) -> dict[str, Any]:
    project = runtime.engine.project
    if body.name:
        project.name = body.name
    store.save(project)
    return {"saved": project.id, "name": project.name}


@app.post("/api/projects/{project_id}/open")
def open_project(project_id: str) -> dict[str, Any]:
    project = store.load(project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    runtime.load(project)
    runtime.start_engine()
    return {"opened": project_id}


@app.get("/api/projects/{project_id}/export")
def export_project(project_id: str) -> dict[str, Any]:
    project = store.load(project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project.model_dump()


@app.post("/api/project/import")
def import_project(project: Project) -> dict[str, Any]:
    store.save(project)
    runtime.load(project)
    runtime.start_engine()
    return {"imported": project.id}


# --------------------------------------------------------------------------- #
# WebSocket
# --------------------------------------------------------------------------- #
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await hub.connect(ws)
    try:
        await ws.send_json(_snapshot_payload())
        while True:
            # keep the socket alive; ignore inbound (UI uses REST for control)
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(ws)
    except Exception:
        hub.disconnect(ws)


# Serve the built frontend if present (frontend/dist).
_dist = REPO_ROOT / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="frontend")
