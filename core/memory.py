"""SQLite WAL Memory Store for GitHub SEO Agent: audit score drift history and winning launch skills."""
import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class SEOMemoryStore:
    def __init__(self, db_path: Optional[str] = None):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.db_path = db_path or os.path.join(root, "seo_memory.db")
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS audit_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    repo_name TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    grade TEXT NOT NULL,
                    checklist_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS launch_skills (
                    channel TEXT PRIMARY KEY,
                    version INTEGER NOT NULL DEFAULT 1,
                    template_body TEXT NOT NULL,
                    lint_score INTEGER NOT NULL DEFAULT 100,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def record_audit_snapshot(
        self, repo_name: str, score: int, grade: str, checklist: List[str]
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            prev = conn.execute(
                "SELECT score FROM audit_history WHERE repo_name = ? ORDER BY id DESC LIMIT 1",
                (repo_name,),
            ).fetchone()
            delta = (score - int(prev["score"])) if prev else 0
            conn.execute(
                """
                INSERT INTO audit_history (repo_name, score, grade, checklist_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (repo_name, int(score), grade, json.dumps(checklist), now),
            )
        return {"repo_name": repo_name, "score": score, "delta": delta, "recorded_at": now}

    def get_audit_history(self, repo_name: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if repo_name:
                rows = conn.execute(
                    "SELECT * FROM audit_history WHERE repo_name = ? ORDER BY id DESC LIMIT ?",
                    (repo_name, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM audit_history ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["checklist"] = json.loads(d["checklist_json"])
            except Exception:
                d["checklist"] = []
            out.append(d)
        return out

    def save_launch_skill(self, channel: str, template_text: str, lint_score: int = 100) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT version FROM launch_skills WHERE channel = ?", (channel,)
            ).fetchone()
            version = (int(existing["version"]) + 1) if existing else 1
            conn.execute(
                """
                INSERT OR REPLACE INTO launch_skills (channel, version, template_body, lint_score, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (channel, version, template_text, int(lint_score), now),
            )
            return version

    def get_best_launch_skill(self, channel: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM launch_skills WHERE channel = ?", (channel,)
            ).fetchone()
        return dict(row) if row else None
