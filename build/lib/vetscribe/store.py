"""Encounter storage. SQLite for the MVP (zero setup); PostgreSQL + pgvector is the planned target.

One row per Omi conversation id, so a repeated webhook delivery updates the same
encounter instead of creating a duplicate.
"""

from __future__ import annotations

import sqlite3
import threading
from typing import List, Optional

from .encounter import Encounter


class EncounterStore:
    def __init__(self, path: str = "vetscribe.db"):
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS encounters ("
            " id TEXT PRIMARY KEY,"
            " omi_conversation_id TEXT UNIQUE NOT NULL,"
            " received_at TEXT NOT NULL,"
            " body TEXT NOT NULL)"
        )
        self._conn.commit()

    def save(self, enc: Encounter) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO encounters (id, omi_conversation_id, received_at, body) VALUES (?, ?, ?, ?)"
                " ON CONFLICT(omi_conversation_id) DO UPDATE SET body = excluded.body",
                (enc.id, enc.omi_conversation_id, enc.received_at.isoformat(), enc.model_dump_json()),
            )
            self._conn.commit()

    def get(self, encounter_id: str) -> Optional[Encounter]:
        row = self._conn.execute("SELECT body FROM encounters WHERE id = ?", (encounter_id,)).fetchone()
        return Encounter.model_validate_json(row[0]) if row else None

    def get_by_conversation(self, conversation_id: str) -> Optional[Encounter]:
        row = self._conn.execute(
            "SELECT body FROM encounters WHERE omi_conversation_id = ?", (conversation_id,)
        ).fetchone()
        return Encounter.model_validate_json(row[0]) if row else None

    def delete(self, encounter_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM encounters WHERE id = ?", (encounter_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def list(self, limit: int = 50) -> List[Encounter]:
        rows = self._conn.execute(
            "SELECT body FROM encounters ORDER BY received_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [Encounter.model_validate_json(r[0]) for r in rows]
