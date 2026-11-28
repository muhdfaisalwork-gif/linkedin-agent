"""Persistent SQLite WAL Human-in-the-Loop (HITL) Approval Queue & Audit Ledger."""
import json
import uuid
from typing import Any, Dict, List, Optional
from core.db.database import get_connection, write_transaction
from .safety import SafetyGuardrails


class HITLQueueManager:
    """
    Stores Tier-3 high-risk outbound actions (DMs, profile edits, posts, job applications)
    with a SHA-256 payload hash lock until a human approves, edits, or rejects them.
    """

    def enqueue_intent(
        self,
        action_type: str,
        target: str,
        payload: Dict[str, Any],
        risk_tier: int = 3,
        traceparent: Optional[str] = None,
    ) -> Dict[str, Any]:
        intent_id = f"hitl-{uuid.uuid4().hex[:12]}"
        tp = traceparent or SafetyGuardrails.generate_traceparent()
        payload_sha256 = SafetyGuardrails.compute_payload_sha256(payload)
        payload_json = json.dumps(payload, ensure_ascii=False)

        with write_transaction() as (_, cursor):
            cursor.execute(
                """
                INSERT INTO hitl_approval_queue
                (intent_id, action_type, risk_tier, target, payload_json, payload_sha256, status, traceparent)
                VALUES (?, ?, ?, ?, ?, ?, 'PENDING_APPROVAL', ?)
                """,
                (intent_id, action_type, risk_tier, target, payload_json, payload_sha256, tp),
            )
            cursor.execute(
                """
                INSERT INTO audit_ledger
                (intent_id, action_type, autonomy_tier, status, payload_sha256, traceparent, details)
                VALUES (?, ?, ?, 'QUEUED_FOR_HITL', ?, ?, ?)
                """,
                (intent_id, action_type, risk_tier, payload_sha256, tp, f"Queued target={target}"),
            )

        return {
            "intent_id": intent_id,
            "status": "queued_for_hitl",
            "action_type": action_type,
            "target": target,
            "payload_sha256": payload_sha256,
            "traceparent": tp,
        }

    def list_pending(self) -> List[Dict[str, Any]]:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT intent_id, action_type, risk_tier, target, payload_json, payload_sha256, status, traceparent, created_at
            FROM hitl_approval_queue
            WHERE status = 'PENDING_APPROVAL'
            ORDER BY created_at DESC
            """
        )
        rows = cursor.fetchall()
        conn.close()
        items = []
        for r in rows:
            item = dict(r)
            try:
                item["payload"] = json.loads(item["payload_json"])
            except Exception:
                item["payload"] = {}
            items.append(item)
        return items

    def get_intent(self, intent_id: str) -> Optional[Dict[str, Any]]:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM hitl_approval_queue WHERE intent_id = ?", (intent_id,))
        row = cursor.fetchone()
        conn.close()
        if not row:
            return None
        d = dict(row)
        try:
            d["payload"] = json.loads(d["payload_json"])
        except Exception:
            d["payload"] = {}
        return d

    def review_intent(
        self,
        intent_id: str,
        approved: bool,
        edited_text: Optional[str] = None,
        reviewer_notes: str = "",
    ) -> Dict[str, Any]:
        item = self.get_intent(intent_id)
        if not item:
            return {"status": "not_found", "message": f"Intent '{intent_id}' not found."}

        if item["status"] != "PENDING_APPROVAL":
            return {"status": "already_resolved", "current_status": item["status"], "intent_id": intent_id}

        payload = dict(item["payload"])
        expected_hash = item["payload_sha256"]
        actual_hash = SafetyGuardrails.compute_payload_sha256(payload)
        if actual_hash != expected_hash:
            return {
                "status": "rejected_tampered",
                "intent_id": intent_id,
                "message": "Payload SHA-256 verification failed; aborting dispatch.",
            }

        if not approved:
            with write_transaction() as (_, cursor):
                cursor.execute(
                    """
                    UPDATE hitl_approval_queue
                    SET status = 'REJECTED_BY_HUMAN', reviewer_notes = ?, resolved_at = CURRENT_TIMESTAMP
                    WHERE intent_id = ?
                    """,
                    (reviewer_notes, intent_id),
                )
                cursor.execute(
                    """
                    INSERT INTO audit_ledger
                    (intent_id, action_type, autonomy_tier, status, payload_sha256, traceparent, details)
                    VALUES (?, ?, ?, 'REJECTED_BY_HUMAN', ?, ?, ?)
                    """,
                    (intent_id, item["action_type"], item["risk_tier"], expected_hash, item.get("traceparent", ""), reviewer_notes or "Rejected in HITL review"),
                )
            return {"status": "rejected_by_human", "intent_id": intent_id, "action_type": item["action_type"]}

        # Apply human edits if provided & recompute hash
        if edited_text is not None and edited_text.strip():
            clean_edit = edited_text.strip()
            if item["action_type"] == "send_dm":
                payload["message_body"] = clean_edit
            elif item["action_type"] == "update_profile":
                if "headline" in payload and payload.get("headline") is not None:
                    payload["headline"] = clean_edit
                else:
                    payload["about"] = clean_edit
            elif item["action_type"] == "publish_post":
                payload["content"] = clean_edit
            expected_hash = SafetyGuardrails.compute_payload_sha256(payload)

        with write_transaction() as (_, cursor):
            cursor.execute(
                """
                UPDATE hitl_approval_queue
                SET status = 'APPROVED', payload_json = ?, payload_sha256 = ?, reviewer_notes = ?, resolved_at = CURRENT_TIMESTAMP
                WHERE intent_id = ?
                """,
                (json.dumps(payload, ensure_ascii=False), expected_hash, reviewer_notes, intent_id),
            )
            cursor.execute(
                """
                INSERT INTO audit_ledger
                (intent_id, action_type, autonomy_tier, status, payload_sha256, traceparent, details)
                VALUES (?, ?, ?, 'APPROVED_FOR_DISPATCH', ?, ?, ?)
                """,
                (intent_id, item["action_type"], item["risk_tier"], expected_hash, item.get("traceparent", ""), reviewer_notes or "Approved by human operator"),
            )

        return {
            "status": "approved",
            "intent_id": intent_id,
            "action_type": item["action_type"],
            "target": item["target"],
            "payload": payload,
            "payload_sha256": expected_hash,
            "traceparent": item.get("traceparent", ""),
        }

    def log_audit_event(
        self,
        intent_id: Optional[str],
        action_type: str,
        autonomy_tier: int,
        status: str,
        payload_sha256: str = "",
        traceparent: str = "",
        details: str = "",
    ) -> None:
        with write_transaction() as (_, cursor):
            cursor.execute(
                """
                INSERT INTO audit_ledger
                (intent_id, action_type, autonomy_tier, status, payload_sha256, traceparent, details)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (intent_id, action_type, autonomy_tier, status, payload_sha256, traceparent, details),
            )

    def list_audit_ledger(self, limit: int = 50) -> List[Dict[str, Any]]:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM audit_ledger ORDER BY id DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]
