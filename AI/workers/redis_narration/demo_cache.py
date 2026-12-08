"""Persistent narrated locations and per-session replay progress for demonstrations."""
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from narration.domain import Position
from narration.geocoding.distance import _distance_m


CREATE_CLIPS = """
    CREATE TABLE IF NOT EXISTS clips (
        id INTEGER PRIMARY KEY,
        lat REAL NOT NULL,
        lon REAL NOT NULL,
        messages TEXT NOT NULL,
        UNIQUE (lat, lon, messages)
    )
"""


def _encode_messages(messages: tuple[dict, ...]) -> str:
    payload = [{key: value for key, value in message.items() if key != 'narration_id'} for message in messages]
    return json.dumps(payload, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


@dataclass(frozen=True)
class CachedNarration:
    id: int
    messages: tuple[dict, ...]


class DemoCache:
    def __init__(self, path: Path, *, radius_m: int, exit_m: int, return_m: int):
        self.path = path
        self.radius_m = radius_m
        self.exit_m = exit_m
        self.return_m = return_m
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                # Preserve clip IDs referenced by the replay history.
                old_clips = db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'clips'",
                ).fetchone()
                if old_clips:
                    db.execute("ALTER TABLE clips RENAME TO old_clips")
                    db.execute(CREATE_CLIPS)
                    db.executemany(
                        "INSERT INTO clips (id, lat, lon, messages) VALUES (?, ?, ?, ?)",
                        ((clip_id, lat, lon, _encode_messages(tuple(json.loads(payload))))
                         for clip_id, lat, lon, payload in db.execute("SELECT id, lat, lon, messages FROM old_clips")),
                    )
                    db.execute("DROP TABLE old_clips")
                db.execute("PRAGMA user_version = 1")
            db.execute(CREATE_CLIPS)
            db.execute("""
                CREATE TABLE IF NOT EXISTS tour_progress (
                    session_id TEXT PRIMARY KEY,
                    start_lat REAL NOT NULL,
                    start_lon REAL NOT NULL,
                    away INTEGER NOT NULL DEFAULT 0
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS published_clips (
                    session_id TEXT NOT NULL,
                    clip_id INTEGER NOT NULL,
                    PRIMARY KEY (session_id, clip_id)
                )
            """)

    def lookup(self, session_id: str, position: Position) -> tuple[bool, CachedNarration | None]:
        """Return whether the location is covered, plus the nearest unused clip if any."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT OR IGNORE INTO tour_progress (session_id, start_lat, start_lon) VALUES (?, ?, ?)",
                (session_id, position.lat, position.lon),
            )
            start_lat, start_lon, away = db.execute(
                "SELECT start_lat, start_lon, away FROM tour_progress WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            distance = _distance_m(position.lat, position.lon, start_lat, start_lon)
            if not away and distance > self.exit_m:
                db.execute("UPDATE tour_progress SET away = 1 WHERE session_id = ?", (session_id,))
            elif away and distance <= self.return_m:
                db.execute("UPDATE tour_progress SET away = 0 WHERE session_id = ?", (session_id,))
                db.execute("DELETE FROM published_clips WHERE session_id = ?", (session_id,))

            # One degree of latitude is about 111 km. Filter by latitude before exact distance.
            lat_span = self.radius_m / 110_000
            db.create_function("distance_m", 2, lambda lat, lon: _distance_m(position.lat, position.lon, lat, lon))
            row = db.execute("""
                SELECT c.id, p.clip_id IS NOT NULL AS already_sent,
                       distance_m(c.lat, c.lon) AS distance
                FROM clips AS c
                LEFT JOIN published_clips AS p ON p.session_id = ? AND p.clip_id = c.id
                WHERE c.lat BETWEEN ? AND ? AND distance <= ?
                ORDER BY already_sent, distance, c.id
                LIMIT 1
            """, (session_id, position.lat - lat_span, position.lat + lat_span, self.radius_m)).fetchone()
            if row is None:
                return False, None
            clip_id, already_sent, _ = row
            if already_sent:
                return True, None
            messages, = db.execute("SELECT messages FROM clips WHERE id = ?", (clip_id,)).fetchone()
            return True, CachedNarration(clip_id, tuple(json.loads(messages)))

    def mark_published(self, session_id: str, clip_id: int) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR IGNORE INTO published_clips VALUES (?, ?)", (session_id, clip_id))

    def save_published(self, position: Position, messages: tuple[dict, ...], *, session_id: str | None = None) -> None:
        clip = (position.lat, position.lon, _encode_messages(messages))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT OR IGNORE INTO clips (lat, lon, messages) VALUES (?, ?, ?)",
                clip,
            )
            if session_id is not None:
                db.execute("""
                    INSERT OR IGNORE INTO published_clips (session_id, clip_id)
                    SELECT ?, id FROM clips WHERE lat = ? AND lon = ? AND messages = ?
                """, (session_id, *clip))
