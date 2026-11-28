"""Deterministic policy guardrails, token-bucket rate limiter, circuit breaker, and W3C tracing."""
import hashlib
import json
import os
import random
import threading
import time
import uuid
from datetime import datetime
from typing import Any, Dict, Optional


class GuardrailError(RuntimeError):
    """Raised when a deterministic guardrail policy blocks an operation."""


class AutonomyTier:
    TIER_0_READ = 0
    TIER_1_LOCAL_WRITE = 1
    TIER_2_REVERSIBLE_EXTERNAL = 2
    TIER_3_HARD_HITL = 3


class SafetyGuardrails:
    """
    Enforces hard safety limits, GCRA-style token-bucket rate limits, daily quotas,
    local active-hours checks, randomized human-paced jitter, and an automatic circuit breaker.
    """

    def __init__(
        self,
        max_actions_per_hour: int = 20,
        burst: int = 5,
        max_daily_posts: int = 3,
        max_daily_dms: int = 15,
        active_start_hour: int = 8,
        active_end_hour: int = 21,
        bypass_active_hours: Optional[bool] = None,
        min_jitter_ms: int = 0,
        max_jitter_ms: int = 0,
    ):
        self.max_actions_per_hour = max(1, max_actions_per_hour)
        self.capacity = float(max(1, burst))
        self.tokens = self.capacity
        self.refill_rate_per_sec = self.max_actions_per_hour / 3600.0
        self.last_refill = time.monotonic()

        self.max_daily_posts = max_daily_posts
        self.max_daily_dms = max_daily_dms
        self.daily_counts: Dict[str, int] = {"publish_post": 0, "send_dm": 0}
        self._daily_date = datetime.now().date()

        self.active_start_hour = active_start_hour
        self.active_end_hour = active_end_hour
        if bypass_active_hours is None:
            env_val = os.getenv("BYPASS_ACTIVE_HOURS", "true").lower()
            self.bypass_active_hours = env_val in ("1", "true", "yes")
        else:
            self.bypass_active_hours = bypass_active_hours

        self.min_jitter_ms = max(0, min_jitter_ms)
        self.max_jitter_ms = max(self.min_jitter_ms, max_jitter_ms)

        self._lock = threading.Lock()
        self._circuit_open = False
        self._circuit_reason = ""
        self._tripped_at: Optional[float] = None

    def trip_circuit_breaker(self, reason: str) -> None:
        with self._lock:
            self._circuit_open = True
            self._circuit_reason = reason
            self._tripped_at = time.time()

    def reset_circuit_breaker(self) -> None:
        with self._lock:
            self._circuit_open = False
            self._circuit_reason = ""
            self._tripped_at = None

    def is_circuit_open(self) -> bool:
        with self._lock:
            return self._circuit_open

    def _reset_daily_if_new_day(self) -> None:
        today = datetime.now().date()
        if today != self._daily_date:
            self.daily_counts = {"publish_post": 0, "send_dm": 0}
            self._daily_date = today

    def _refill_tokens(self) -> None:
        now = time.monotonic()
        elapsed = max(0.0, now - self.last_refill)
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate_per_sec)
        self.last_refill = now

    def check_active_hours(self, current_hour: Optional[int] = None) -> bool:
        if self.bypass_active_hours:
            return True
        hour = datetime.now().hour if current_hour is None else current_hour
        return self.active_start_hour <= hour < self.active_end_hour

    @staticmethod
    def generate_traceparent() -> str:
        """Generates a W3C Trace Context traceparent header."""
        trace_id = uuid.uuid4().hex
        span_id = uuid.uuid4().hex[:16]
        return f"00-{trace_id}-{span_id}-01"

    @staticmethod
    def compute_payload_sha256(payload: Dict[str, Any]) -> str:
        """Computes a canonical SHA-256 hex digest for payload integrity locking."""
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def evaluate_gate(
        self,
        action_type: str,
        risk_tier: int,
        lint_passed: bool = True,
        current_hour: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Deterministically classifies whether an action can execute, must pause in HITL, or is blocked.
        """
        with self._lock:
            self._reset_daily_if_new_day()

            if self._circuit_open:
                return {
                    "allowed": False,
                    "decision": "circuit_open",
                    "reason": f"Circuit breaker OPEN: {self._circuit_reason}",
                }

            if risk_tier <= AutonomyTier.TIER_0_READ:
                return {"allowed": True, "decision": "execute_immediately", "reason": "Tier 0 autonomous read."}

            if not lint_passed:
                return {
                    "allowed": False,
                    "decision": "rejected_guardrail",
                    "reason": "Style & receipt linter check failed for outbound text.",
                }

            if risk_tier == AutonomyTier.TIER_1_LOCAL_WRITE:
                return {"allowed": True, "decision": "execute_immediately", "reason": "Tier 1 reversible local write."}

            if risk_tier >= AutonomyTier.TIER_3_HARD_HITL:
                if action_type == "send_dm" and self.daily_counts.get("send_dm", 0) >= self.max_daily_dms:
                    return {
                        "allowed": False,
                        "decision": "rejected_guardrail",
                        "reason": f"Daily quota exceeded for send_dm ({self.max_daily_dms}/day).",
                    }
                return {
                    "allowed": True,
                    "decision": "pause_for_hitl",
                    "reason": "Tier 3 high-risk action requires human approval before external dispatch.",
                }

            # Tier 2: Check active hours, daily post quota, and token bucket
            if not self.check_active_hours(current_hour=current_hour):
                return {
                    "allowed": False,
                    "decision": "rejected_guardrail",
                    "reason": f"Outside local active hours ({self.active_start_hour}:00-{self.active_end_hour}:00).",
                }

            if action_type == "publish_post" and self.daily_counts.get("publish_post", 0) >= self.max_daily_posts:
                return {
                    "allowed": False,
                    "decision": "rejected_guardrail",
                    "reason": f"Daily quota exceeded for publish_post ({self.max_daily_posts}/day).",
                }

            self._refill_tokens()
            if self.tokens < 1.0:
                return {
                    "allowed": False,
                    "decision": "rejected_guardrail",
                    "reason": "Hourly rate-limit token bucket exhausted.",
                }

            return {"allowed": True, "decision": "execute_immediately", "reason": "Tier 2 policy checks passed."}

    def acquire_permit(self, action_type: str, apply_jitter: bool = False) -> Dict[str, Any]:
        """Consumes a rate-limit token and increments daily usage after checks pass."""
        with self._lock:
            self._reset_daily_if_new_day()
            if self._circuit_open:
                return {"allowed": False, "reason": f"Circuit breaker OPEN: {self._circuit_reason}"}
            if not self.check_active_hours():
                return {"allowed": False, "reason": "Outside active hours window."}
            self._refill_tokens()
            if self.tokens < 1.0:
                return {"allowed": False, "reason": "Rate limit exceeded."}

            if action_type == "publish_post":
                if self.daily_counts.get("publish_post", 0) >= self.max_daily_posts:
                    return {"allowed": False, "reason": "Daily publish_post quota exceeded."}
                self.daily_counts["publish_post"] = self.daily_counts.get("publish_post", 0) + 1
            elif action_type == "send_dm":
                if self.daily_counts.get("send_dm", 0) >= self.max_daily_dms:
                    return {"allowed": False, "reason": "Daily send_dm quota exceeded."}
                self.daily_counts["send_dm"] = self.daily_counts.get("send_dm", 0) + 1

            self.tokens -= 1.0

        if apply_jitter and self.max_jitter_ms > 0:
            delay_s = random.randint(self.min_jitter_ms, self.max_jitter_ms) / 1000.0
            time.sleep(delay_s)

        return {"allowed": True, "remaining_tokens": round(self.tokens, 2)}

    def status_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            self._reset_daily_if_new_day()
            self._refill_tokens()
            return {
                "circuit_open": self._circuit_open,
                "circuit_reason": self._circuit_reason,
                "tripped_at": self._tripped_at,
                "tokens_available": round(self.tokens, 2),
                "max_tokens_burst": int(self.capacity),
                "max_actions_per_hour": self.max_actions_per_hour,
                "daily_counts": dict(self.daily_counts),
                "daily_limits": {"publish_post": self.max_daily_posts, "send_dm": self.max_daily_dms},
                "active_hours_window": f"{self.active_start_hour:02d}:00-{self.active_end_hour:02d}:00",
                "bypass_active_hours": self.bypass_active_hours,
            }
