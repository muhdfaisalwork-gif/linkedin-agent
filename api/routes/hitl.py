"""API routes for Risk-Tiered Guardrails, Circuit Breaker, HITL Approval Queue, and Audit Ledger."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Any, Dict, Optional

from core.linkedin.dispatcher import LinkedInDispatcher

router = APIRouter(prefix="/api/hitl", tags=["hitl"])
dispatcher = LinkedInDispatcher()


class EnqueueIntentRequest(BaseModel):
    action_type: str  # send_dm, update_profile, publish_post, job_application
    target: str
    payload: Dict[str, Any]


class ReviewIntentRequest(BaseModel):
    intent_id: str
    approved: bool
    edited_text: Optional[str] = None
    reviewer_notes: str = ""


class CircuitTripRequest(BaseModel):
    reason: str = "Manual operator emergency halt"


@router.get("/pending")
def get_pending_approvals():
    """Returns Tier-3 actions queued for human approval plus current guardrail state."""
    return {
        "items": dispatcher.hitl_queue.list_pending(),
        "guardrails": dispatcher.guardrails.status_snapshot(),
    }


@router.post("/enqueue")
def enqueue_hitl_intent(req: EnqueueIntentRequest):
    """Places a high-risk action into the SHA-256 locked HITL approval queue."""
    res = dispatcher.enqueue_high_risk_intent(req.action_type, req.target, req.payload)
    if res.get("status") in ("circuit_open", "rejected_guardrail"):
        raise HTTPException(status_code=429, detail=res.get("message", "Blocked by guardrails"))
    return res


@router.post("/review")
def review_hitl_intent(req: ReviewIntentRequest):
    """Approves (and dispatches exact payload) or rejects a queued HITL intent."""
    review_res = dispatcher.hitl_queue.review_intent(
        intent_id=req.intent_id,
        approved=req.approved,
        edited_text=req.edited_text,
        reviewer_notes=req.reviewer_notes,
    )
    if review_res.get("status") == "not_found":
        raise HTTPException(status_code=404, detail=review_res["message"])
    if review_res.get("status") == "approved":
        return dispatcher.dispatch_approved_hitl_intent(review_res)
    return {"review": review_res}


@router.get("/audit-log")
def get_audit_log(limit: int = 50):
    """Returns append-only audit ledger entries with W3C traceparent and SHA-256 hashes."""
    return {"entries": dispatcher.hitl_queue.list_audit_ledger(limit=limit)}


@router.get("/guardrails")
def get_guardrails_status():
    """Returns live rate-limiter, daily quota, and circuit-breaker telemetry."""
    return {
        "guardrails": dispatcher.guardrails.status_snapshot(),
        "official_api": dispatcher.rest_client.token_expiry_status(),
    }


@router.post("/circuit-breaker/trip")
def trip_circuit_breaker(req: CircuitTripRequest):
    dispatcher.guardrails.trip_circuit_breaker(req.reason)
    dispatcher.hitl_queue.log_audit_event(None, "circuit_breaker", 3, "TRIPPED", details=req.reason)
    return {"status": "tripped", "guardrails": dispatcher.guardrails.status_snapshot()}


@router.post("/circuit-breaker/reset")
def reset_circuit_breaker():
    dispatcher.guardrails.reset_circuit_breaker()
    dispatcher.hitl_queue.log_audit_event(None, "circuit_breaker", 3, "RESET", details="Operator reset circuit breaker")
    return {"status": "reset", "guardrails": dispatcher.guardrails.status_snapshot()}
