"""Local SQLite register of completed analysis metadata; uploaded videos are never stored."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3


class AnalysisHistory:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS analyses (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                batch_id TEXT,
                result_json TEXT NOT NULL
            )""")
            connection.execute("CREATE INDEX IF NOT EXISTS analyses_created ON analyses(created_at DESC)")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def save(self, result):
        # Keep result metadata, never the video, face images or spectrogram.
        summary = deepcopy(result)
        summary["evidence"] = []
        if isinstance(summary.get("audio"), dict):
            summary["audio"].pop("spectrogram_url", None)
        payload = json.dumps(summary, ensure_ascii=False)
        with self._connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO analyses (id, created_at, batch_id, result_json) VALUES (?, ?, ?, ?)",
                (summary["id"], summary["created_at"], summary.get("batch_id"), payload),
            )

    def get(self, identifier):
        with self._connect() as connection:
            row = connection.execute("SELECT result_json FROM analyses WHERE id = ?", (identifier,)).fetchone()
        return json.loads(row[0]) if row else None

    def all(self):
        with self._connect() as connection:
            rows = connection.execute("SELECT result_json FROM analyses ORDER BY created_at DESC, id DESC").fetchall()
        return [json.loads(row[0]) for row in rows]
