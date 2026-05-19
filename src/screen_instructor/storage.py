from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

from screen_instructor.schemas import EventRecord, Manifest


def initialize_database(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS runs (
              run_id TEXT PRIMARY KEY,
              video_id TEXT NOT NULL,
              source_video_path TEXT NOT NULL,
              created_at TEXT NOT NULL,
              status TEXT NOT NULL,
              manifest_json TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS artifacts (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              run_id TEXT NOT NULL,
              kind TEXT NOT NULL,
              path TEXT NOT NULL,
              created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
              event_id TEXT PRIMARY KEY,
              run_id TEXT NOT NULL,
              t_start REAL NOT NULL,
              t_end REAL NOT NULL,
              screen_type TEXT NOT NULL,
              event_type TEXT NOT NULL,
              title TEXT NOT NULL,
              confidence REAL NOT NULL,
              event_json TEXT NOT NULL
            )
            """
        )


def record_run(path: Path, manifest: Manifest, status: str = "ingested") -> None:
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            INSERT INTO runs (run_id, video_id, source_video_path, created_at, status, manifest_json)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
              video_id=excluded.video_id,
              source_video_path=excluded.source_video_path,
              created_at=excluded.created_at,
              status=excluded.status,
              manifest_json=excluded.manifest_json
            """,
            (
                manifest.run_id,
                manifest.video_id,
                manifest.source_video_path,
                manifest.created_at,
                status,
                json.dumps(manifest.to_dict(), sort_keys=True),
            ),
        )


def update_run_status(path: Path, run_id: str, status: str) -> None:
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE runs SET status = ? WHERE run_id = ?",
            (status, run_id),
        )


def record_artifact(path: Path, run_id: str, kind: str, artifact_path: Path) -> None:
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO artifacts (run_id, kind, path) VALUES (?, ?, ?)",
            (run_id, kind, str(artifact_path)),
        )


def record_events(path: Path, run_id: str, events: Iterable[EventRecord]) -> None:
    with sqlite3.connect(path) as connection:
        connection.executemany(
            """
            INSERT INTO events (event_id, run_id, t_start, t_end, screen_type, event_type, title, confidence, event_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(event_id) DO UPDATE SET
              run_id=excluded.run_id,
              t_start=excluded.t_start,
              t_end=excluded.t_end,
              screen_type=excluded.screen_type,
              event_type=excluded.event_type,
              title=excluded.title,
              confidence=excluded.confidence,
              event_json=excluded.event_json
            """,
            [
                (
                    event.event_id,
                    run_id,
                    event.t_start,
                    event.t_end,
                    event.screen_type,
                    event.event_type,
                    event.title,
                    event.confidence,
                    json.dumps(event.to_dict(), sort_keys=True),
                )
                for event in events
            ],
        )
