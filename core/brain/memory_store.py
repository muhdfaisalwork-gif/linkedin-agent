"""Tiered Memory Architecture: Working, Episodic Vector Recall, Bi-Temporal CRM Graph, and Voyager Skill Library."""
import json
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from core.db.database import get_connection, write_transaction


class TieredMemoryStore:
    """
    Implements Generative Agents (Park et al., 2023), MemGPT (Packer et al., 2023),
    Zep/Graphiti Bi-Temporal Edges (valid_at / invalid_at), and Voyager Skill Library.
    """

    def __init__(self) -> None:
        self.working_memory: Dict[str, Any] = {
            "active_task": None,
            "thread_messages": [],
            "tool_outputs": [],
        }

    @staticmethod
    def _lightweight_embed(text: str, dims: int = 32) -> List[float]:
        vec = [0.0] * dims
        tokens = re.findall(r"[a-z0-9_]+", (text or "").lower())
        for idx, token in enumerate(tokens):
            slot = sum((i + 1) * ord(ch) for i, ch in enumerate(token)) % dims
            vec[slot] += 1.0 / (1.0 + idx * 0.05)
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [round(v / norm, 4) for v in vec]

    @staticmethod
    def _cosine(a: List[float], b: List[float]) -> float:
        return sum(x * y for x, y in zip(a, b))

    # ---- EPISODIC MEMORY ----
    def log_episode(
        self,
        event_id: str,
        event_type: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        importance: float = 0.7,
    ) -> None:
        emb = self._lightweight_embed(content)
        now = datetime.now(timezone.utc).isoformat()
        with write_transaction() as (_, cursor):
            cursor.execute(
                """
                INSERT OR REPLACE INTO episodic_memory
                (event_id, event_type, content, metadata_json, importance, embedding_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    event_type,
                    content,
                    json.dumps(metadata or {}, ensure_ascii=False),
                    float(importance),
                    json.dumps(emb),
                    now,
                ),
            )

    def retrieve_episodes(self, query: str, top_k: int = 5, event_type: Optional[str] = None) -> List[Dict[str, Any]]:
        q_emb = self._lightweight_embed(query)
        conn = get_connection()
        cursor = conn.cursor()
        if event_type:
            cursor.execute(
                "SELECT * FROM episodic_memory WHERE event_type = ? ORDER BY created_at DESC LIMIT 100",
                (event_type,),
            )
        else:
            cursor.execute("SELECT * FROM episodic_memory ORDER BY created_at DESC LIMIT 100")
        rows = cursor.fetchall()
        conn.close()

        scored = []
        for idx, r in enumerate(rows):
            try:
                emb = json.loads(r["embedding_json"])
            except Exception:
                emb = []
            sim = self._cosine(q_emb, emb) if len(emb) == len(q_emb) else 0.0
            recency_bonus = max(0.0, 1.0 - (idx * 0.02))
            score = 0.50 * sim + 0.35 * float(r["importance"]) + 0.15 * recency_bonus
            d = dict(r)
            try:
                d["metadata"] = json.loads(d["metadata_json"])
            except Exception:
                d["metadata"] = {}
            d["retrieval_score"] = round(score, 4)
            scored.append((score, d))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item[1] for item in scored[:top_k]]

    # ---- BI-TEMPORAL SEMANTIC CONTACTS (Zep / Graphiti style valid_at / invalid_at) ----
    def upsert_contact(
        self,
        contact_id: str,
        name: str,
        role_or_headline: str = "",
        company: str = "",
        category: str = "peer",
        fit_score: float = 0.5,
        source_url: str = "",
        notes: str = "",
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with write_transaction() as (_, cursor):
            cursor.execute(
                """
                INSERT OR REPLACE INTO semantic_contacts
                (contact_id, name, role_or_headline, company, category, fit_score, source_url, notes, valid_at, invalid_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, COALESCE((SELECT valid_at FROM semantic_contacts WHERE contact_id = ?), ?), NULL, ?)
                """,
                (contact_id, name, role_or_headline, company, category, fit_score, source_url, notes, contact_id, now, now),
            )

    def invalidate_contact(self, contact_id: str, reason: str = "") -> bool:
        """Marks an edge invalid_at without deleting historical context."""
        now = datetime.now(timezone.utc).isoformat()
        with write_transaction() as (_, cursor):
            cursor.execute(
                """
                UPDATE semantic_contacts
                SET invalid_at = ?, notes = CASE WHEN notes IS NULL OR notes = '' THEN ? ELSE notes || ' | ' || ? END, updated_at = ?
                WHERE contact_id = ? AND invalid_at IS NULL
                """,
                (now, reason, reason, now, contact_id),
            )
            return cursor.rowcount > 0

    def get_active_contacts(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        conn = get_connection()
        cursor = conn.cursor()
        if category:
            cursor.execute(
                "SELECT * FROM semantic_contacts WHERE invalid_at IS NULL AND category = ? ORDER BY fit_score DESC",
                (category,),
            )
        else:
            cursor.execute("SELECT * FROM semantic_contacts WHERE invalid_at IS NULL ORDER BY fit_score DESC")
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def get_contact_history(self, contact_id: str) -> Optional[Dict[str, Any]]:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM semantic_contacts WHERE contact_id = ?", (contact_id,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None

    # ---- VOYAGER VERSIONED SKILL LIBRARY ----
    def save_skill(
        self,
        skill_name: str,
        workflow_type: str,
        template_body: str,
        success_rate: float = 0.85,
    ) -> int:
        with write_transaction() as (_, cursor):
            cursor.execute("SELECT version, usage_count FROM skill_library WHERE skill_name = ?", (skill_name,))
            existing = cursor.fetchone()
            version = (existing["version"] + 1) if existing else 1
            usage_count = (existing["usage_count"] + 1) if existing else 1
            cursor.execute(
                """
                INSERT OR REPLACE INTO skill_library
                (skill_name, version, workflow_type, template_body, success_rate, usage_count, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                (skill_name, version, workflow_type, template_body, float(success_rate), usage_count),
            )
            return version

    def retrieve_best_skill(self, workflow_type: str) -> Optional[Dict[str, Any]]:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM skill_library
            WHERE workflow_type = ?
            ORDER BY success_rate DESC, version DESC LIMIT 1
            """,
            (workflow_type,),
        )
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None

    def list_skills(self) -> List[Dict[str, Any]]:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM skill_library ORDER BY success_rate DESC, version DESC")
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]
