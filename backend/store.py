"""Project persistence: SQLite index + JSON project files.

Projects are stored as JSON blobs in a SQLite table (so the app has a real DB as
per the tech spec) and can also be exported/imported as plain JSON files under
projects/. The engine never depends on this module.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

from core.models import Project

REPO_ROOT = Path(__file__).resolve().parents[1]
PROJECTS_DIR = REPO_ROOT / "projects"
DB_PATH = PROJECTS_DIR / "senecasim.sqlite"


class ProjectStore:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        PROJECTS_DIR.mkdir(exist_ok=True)
        self.db_path = db_path
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS projects (
                   id TEXT PRIMARY KEY,
                   name TEXT,
                   updated REAL,
                   blob TEXT
               )"""
        )
        self._conn.commit()

    def save(self, project: Project) -> None:
        blob = project.model_dump_json()
        self._conn.execute(
            "INSERT INTO projects (id, name, updated, blob) VALUES (?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, updated=excluded.updated, blob=excluded.blob",
            (project.id, project.name, time.time(), blob),
        )
        self._conn.commit()
        # also mirror to a JSON file for easy export/versioning
        (PROJECTS_DIR / f"{project.id}.json").write_text(
            json.dumps(json.loads(blob), indent=2)
        )

    def load(self, project_id: str) -> Optional[Project]:
        row = self._conn.execute(
            "SELECT blob FROM projects WHERE id=?", (project_id,)
        ).fetchone()
        if row:
            return Project.model_validate_json(row[0])
        # fall back to a JSON file if present
        f = PROJECTS_DIR / f"{project_id}.json"
        if f.exists():
            return Project.model_validate_json(f.read_text())
        return None

    def list(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT id, name, updated FROM projects ORDER BY updated DESC"
        ).fetchall()
        return [{"id": r[0], "name": r[1], "updated": r[2]} for r in rows]

    def delete(self, project_id: str) -> None:
        self._conn.execute("DELETE FROM projects WHERE id=?", (project_id,))
        self._conn.commit()
        f = PROJECTS_DIR / f"{project_id}.json"
        if f.exists():
            f.unlink()

    def close(self) -> None:
        self._conn.close()
