"""One small SQLite file per upload, next to a JSON file that describes it. Both are deleted after a day."""

import json
import re
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

SCHEMA = """CREATE TABLE sales (
    order_id TEXT, sold_on TEXT NOT NULL, product TEXT NOT NULL, quantity REAL, amount REAL NOT NULL, channel TEXT
)"""


class Store:
    def __init__(self, folder: Path, ttl_hours: int):
        self.folder = folder
        self.ttl = ttl_hours * 3600

    def _path(self, dataset_id: str, suffix: str) -> Path:
        return self.folder / f"{dataset_id}{suffix}"

    def create(self, rows: list[tuple], columns: list[str], report: dict, name: str) -> dict:
        self.folder.mkdir(parents=True, exist_ok=True)
        # Knowing the id is what grants access, so it must be impossible to guess.
        dataset_id = secrets.token_urlsafe(32)
        with closing(sqlite3.connect(self._path(dataset_id, ".db"))) as db, db:
            db.execute(SCHEMA)
            db.executemany("INSERT INTO sales VALUES (?, ?, ?, ?, ?, ?)", rows)
            first, last = db.execute("SELECT min(sold_on), max(sold_on) FROM sales").fetchone()
            channels = [row[0] for row in db.execute("SELECT DISTINCT channel FROM sales WHERE channel IS NOT NULL")]
        info = {
            "id": dataset_id,
            "name": name,
            "columns": columns,
            "first_date": first,
            "last_date": last,
            "channels": sorted(channels)[:20],
            "report": report,
            "expires_at": int(time.time()) + self.ttl,
        }
        self._path(dataset_id, ".json").write_text(json.dumps(info), encoding="utf-8")
        return info

    def get(self, dataset_id: str) -> tuple[dict, Path] | None:
        if not re.fullmatch(r"[\w-]{43}", dataset_id, re.ASCII):
            return None
        try:
            info = json.loads(self._path(dataset_id, ".json").read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return None
        if info["expires_at"] <= time.time():
            return None
        return info, self._path(dataset_id, ".db")

    def delete(self, dataset_id: str) -> bool:
        if self.get(dataset_id) is None:
            return False
        self._path(dataset_id, ".json").unlink(missing_ok=True)
        self._path(dataset_id, ".db").unlink(missing_ok=True)
        return True

    def purge(self) -> None:
        if not self.folder.exists():
            return
        for path in self.folder.iterdir():
            if path.suffix in (".db", ".json") and path.stat().st_mtime + self.ttl <= time.time():
                path.unlink(missing_ok=True)
