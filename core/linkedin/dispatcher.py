import os
from typing import Dict, Any, Optional
from .browser_agent import LinkedInBrowserAgent
from .publora_client import PubloraClient
from .rest_client import LinkedInRestClient
from core.guardrails.safety import SafetyGuardrails, AutonomyTier
from core.guardrails.hitl_queue import HITLQueueManager
from core.security.url_guard import validate_external_url, safe_storage_image_path


class LinkedInDispatcher:
    """Dispatches publishing and profile update actions through safety guardrails & HITL gates."""

    def __init__(
        self,
        browser_agent: Optional[LinkedInBrowserAgent] = None,
        publora: Optional[PubloraClient] = None,
        rest_client: Optional[LinkedInRestClient] = None,
        guardrails: Optional[SafetyGuardrails] = None,
        hitl_queue: Optional[HITLQueueManager] = None,
    ):
        self.browser_agent = browser_agent or LinkedInBrowserAgent()
        self.publora = publora or PubloraClient()
        self.guardrails = guardrails or SafetyGuardrails()
        self.rest_client = rest_client or LinkedInRestClient(guardrails=self.guardrails)
        self.hitl_queue = hitl_queue or HITLQueueManager()

    def get_active_backend(self) -> str:
        mode = os.getenv("LINKEDIN_EXECUTION_MODE")
        if not mode:
            try:
                from core.db.database import get_connection
                conn = get_connection()
                c = conn.cursor()
                c.execute("SELECT value FROM settings WHERE key = 'LINKEDIN_EXECUTION_MODE' LIMIT 1")
                row = c.fetchone()
                conn.close()
                if row and row[0]:
                    mode = row[0]
            except Exception:
                pass
        mode = (mode or "manual").lower()

        if mode == "official_api":
            return "official_api"
        if mode == "browser" and self.browser_agent.is_authenticated():
            return "browser"
        elif mode == "publora" and self.publora.is_configured():
            return "publora"
        return "manual"

    def enqueue_high_risk_intent(
        self, action_type: str, target: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Places a Tier-3 high-risk intent into the SQLite WAL HITL approval queue."""
        gate = self.guardrails.evaluate_gate(action_type, AutonomyTier.TIER_3_HARD_HITL, lint_passed=True)
        if not gate["allowed"]:
            return {"status": gate["decision"], "message": gate["reason"]}
        return self.hitl_queue.enqueue_intent(
            action_type=action_type,
            target=target,
            payload=payload,
            risk_tier=AutonomyTier.TIER_3_HARD_HITL,
        )

    def publish_post(
        self,
        content: str,
        image_url: Optional[str] = None,
        require_hitl: Optional[bool] = None,
        author_urn: Optional[str] = None,
    ) -> Dict[str, Any]:
        if self.guardrails.is_circuit_open():
            return {"status": "circuit_open", "message": "Circuit breaker OPEN; write halted."}

        enforce_hitl = require_hitl if require_hitl is not None else (os.getenv("HITL_ENFORCE_HIGH_RISK", "false").lower() == "true")
        if enforce_hitl:
            return self.enqueue_high_risk_intent(
                "publish_post",
                author_urn or "linkedin_feed",
                {"content": content, "image_url": image_url, "author_urn": author_urn},
            )

        backend = self.get_active_backend()

        if backend == "official_api":
            permit = self.guardrails.acquire_permit("publish_post")
            if not permit.get("allowed"):
                return {"status": "rejected_guardrail", "message": permit.get("reason")}
            tp = self.guardrails.generate_traceparent()
            res = self.rest_client.publish_post(text=content, author_urn=author_urn, traceparent=tp)
            self.hitl_queue.log_audit_event(None, "publish_post", AutonomyTier.TIER_2_REVERSIBLE_EXTERNAL, res.get("status", "unknown"), traceparent=tp)
            return res

        if backend == "browser":
            # Map storage image url safely via path confinement + SSRF guard
            local_image = None
            if image_url:
                norm_img = str(image_url).replace("\\", "/").strip()
                if norm_img.startswith("http://") or norm_img.startswith("https://"):
                    ok, validated_url = validate_external_url(norm_img)
                    if ok:
                        try:
                            import requests
                            import uuid
                            img_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "storage", "images")
                            os.makedirs(img_dir, exist_ok=True)
                            tmp_path = os.path.join(img_dir, f"tmp_remote_{uuid.uuid4().hex[:8]}.jpg")
                            res = requests.get(validated_url, timeout=20, allow_redirects=False)
                            if res.status_code == 200:
                                with open(tmp_path, "wb") as f:
                                    f.write(res.content)
                                local_image = tmp_path
                        except Exception:
                            pass
                else:
                    local_image = safe_storage_image_path(image_url)

            permit = self.guardrails.acquire_permit("publish_post")
            if not permit.get("allowed"):
                return {"status": "rejected_guardrail", "message": permit.get("reason")}
            return self.browser_agent.publish_post(content, local_image)

        elif backend == "publora":
            permit = self.guardrails.acquire_permit("publish_post")
            if not permit.get("allowed"):
                return {"status": "rejected_guardrail", "message": permit.get("reason")}
            media = [image_url] if image_url and image_url.startswith("http") and validate_external_url(image_url)[0] else []
            return self.publora.create_post(content, media_urls=media)

        else:
            # Manual Mode
            return {
                "status": "manual",
                "message": "Post ready. Copy text to LinkedIn or connect your Browser session for 1-click auto-posting.",
                "clipboard_ready": True,
                "linkedin_composer_url": "https://www.linkedin.com/feed/?shareActive=true"
            }

    def update_profile(
        self,
        headline: Optional[str] = None,
        about: Optional[str] = None,
        require_hitl: Optional[bool] = None,
    ) -> Dict[str, Any]:
        if self.guardrails.is_circuit_open():
            return {"status": "circuit_open", "message": "Circuit breaker OPEN; profile edit halted."}

        enforce_hitl = require_hitl if require_hitl is not None else (os.getenv("HITL_ENFORCE_HIGH_RISK", "false").lower() == "true")
        if enforce_hitl:
            return self.enqueue_high_risk_intent(
                "update_profile",
                "profile_intro_about",
                {"headline": headline, "about": about},
            )

        backend = self.get_active_backend()
        if backend == "browser":
            return self.browser_agent.update_profile(headline=headline, about=about)
        else:
            return {
                "status": "manual",
                "message": "Profile copy generated. Navigate to LinkedIn to paste into your Headline/About, or connect Browser session.",
                "profile_url": "https://www.linkedin.com/in/me/edit/intro/"
            }

    def reply_to_comment(self, post_url: str, reply_text: str) -> Dict[str, Any]:
        if self.guardrails.is_circuit_open():
            return {"status": "circuit_open", "message": "Circuit breaker OPEN; comment reply halted."}

        backend = self.get_active_backend()
        if backend == "browser":
            return self.browser_agent.reply_to_comment(post_url=post_url, reply_text=reply_text)
        return {
            "status": "manual",
            "message": "Reply copied to clipboard. Paste into your LinkedIn post thread.",
            "post_url": post_url
        }

    def send_dm(
        self,
        recipient: str,
        message_text: str,
        require_hitl: Optional[bool] = None,
    ) -> Dict[str, Any]:
        if self.guardrails.is_circuit_open():
            return {"status": "circuit_open", "message": "Circuit breaker OPEN; DM send halted."}

        enforce_hitl = require_hitl if require_hitl is not None else (os.getenv("HITL_ENFORCE_HIGH_RISK", "false").lower() == "true")
        if enforce_hitl:
            return self.enqueue_high_risk_intent(
                "send_dm",
                recipient,
                {"recipient": recipient, "message_body": message_text},
            )

        backend = self.get_active_backend()
        if backend == "browser":
            permit = self.guardrails.acquire_permit("send_dm")
            if not permit.get("allowed"):
                return {"status": "rejected_guardrail", "message": permit.get("reason")}
            return self.browser_agent.send_dm(recipient_profile_or_thread=recipient, message_text=message_text)
        return {
            "status": "manual",
            "message": "Direct message drafted and copied to clipboard.",
            "recipient": recipient
        }

    def dispatch_approved_hitl_intent(self, review_result: Dict[str, Any]) -> Dict[str, Any]:
        """Executes the exact SHA-256 verified payload approved in the HITL queue."""
        if review_result.get("status") != "approved":
            return review_result
        action_type = review_result["action_type"]
        payload = review_result["payload"]
        if action_type == "send_dm":
            dispatch_res = self.send_dm(
                recipient=payload.get("recipient", review_result.get("target", "")),
                message_text=payload.get("message_body", ""),
                require_hitl=False,
            )
        elif action_type == "update_profile":
            dispatch_res = self.update_profile(
                headline=payload.get("headline"),
                about=payload.get("about"),
                require_hitl=False,
            )
        elif action_type == "publish_post":
            dispatch_res = self.publish_post(
                content=payload.get("content", ""),
                image_url=payload.get("image_url"),
                author_urn=payload.get("author_urn"),
                require_hitl=False,
            )
        else:
            dispatch_res = {"status": "manual", "message": f"Reviewed {action_type} payload ready."}

        self.hitl_queue.log_audit_event(
            review_result.get("intent_id"),
            action_type,
            AutonomyTier.TIER_3_HARD_HITL,
            f"DISPATCH_{dispatch_res.get('status', 'done').upper()}",
            payload_sha256=review_result.get("payload_sha256", ""),
            traceparent=review_result.get("traceparent", ""),
            details=dispatch_res.get("message", ""),
        )
        return {"review": review_result, "dispatch_result": dispatch_res}

    def publish_now(self, content: str, image_path: Optional[str] = None) -> Dict[str, Any]:
        """Convenience alias for MCP and external clients."""
        return self.publish_post(content=content, image_url=image_path)


# Backwards compatibility alias for MCP and external tooling
PostDispatcher = LinkedInDispatcher
