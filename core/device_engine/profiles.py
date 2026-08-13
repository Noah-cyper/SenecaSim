"""Device profile loading and schema validation.

A DeviceProfile is *data*. The engine reads it to build a working device; there
is no per-model code anywhere. Every profile is validated against
devices/schema/device.schema.json before use.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import jsonschema

# devices/ layout: <repo>/devices/{schema,seneca,...}
DEVICES_DIR = Path(__file__).resolve().parents[2] / "devices"
SCHEMA_PATH = DEVICES_DIR / "schema" / "device.schema.json"


class DeviceProfile(dict):
    """Thin dict wrapper so callers can use attribute-ish helpers if desired."""

    @property
    def ref(self) -> str:
        return f"{self.get('manufacturer', '?')}/{self.get('model', '?')}"


@lru_cache(maxsize=1)
def _schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text())


def validate_profile(profile: dict[str, Any]) -> None:
    """Raise jsonschema.ValidationError if the profile is invalid."""
    jsonschema.validate(instance=profile, schema=_schema())


def load_profile(path: str | Path) -> DeviceProfile:
    data = json.loads(Path(path).read_text())
    validate_profile(data)
    return DeviceProfile(data)


def load_all_profiles(root: str | Path | None = None) -> dict[str, DeviceProfile]:
    """Load and validate every *.json profile under devices/ (excluding schema).

    Returns a dict keyed by "MANUFACTURER/MODEL".
    """
    base = Path(root) if root else DEVICES_DIR
    profiles: dict[str, DeviceProfile] = {}
    for p in sorted(base.rglob("*.json")):
        if "schema" in p.parts:
            continue
        prof = load_profile(p)
        profiles[prof.ref] = prof
    return profiles


def find_profile(model: str, root: str | Path | None = None) -> DeviceProfile | None:
    for ref, prof in load_all_profiles(root).items():
        if prof.get("model", "").lower() == model.lower():
            return prof
    return None
