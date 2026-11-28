"""Official LinkedIn Posts REST API client (versioned 202611 + X-Restli-Protocol-Version 2.0.0)."""
import os
import time
import uuid
from typing import Any, Dict, Optional
import requests

from core.guardrails.safety import SafetyGuardrails


class LinkedInRestClient:
    """
    Compliant client for LinkedIn's versioned Posts API (/rest/posts).
    Supports both personal member URNs (Share on LinkedIn) and organization/Company Page URNs
    (Community Management API), plus deterministic sandbox dry-run mode when unconfigured.
    """

    BASE_URL = "https://api.linkedin.com/rest/posts"
    DEFAULT_API_VERSION = "202611"

    def __init__(
        self,
        access_token: Optional[str] = None,
        author_urn: Optional[str] = None,
        api_version: Optional[str] = None,
        guardrails: Optional[SafetyGuardrails] = None,
    ):
        self.access_token = access_token or os.getenv("LINKEDIN_ACCESS_TOKEN")
        self.author_urn = author_urn or os.getenv("LINKEDIN_AUTHOR_URN", "urn:li:person:me")
        self.api_version = api_version or os.getenv("LINKEDIN_API_VERSION", self.DEFAULT_API_VERSION)
        self.guardrails = guardrails

    def is_configured(self) -> bool:
        return bool(self.access_token and self.author_urn)

    def token_expiry_status(self) -> Dict[str, Any]:
        issued_raw = os.getenv("LINKEDIN_TOKEN_ISSUED_AT")
        if not issued_raw:
            return {"configured": bool(self.access_token), "days_remaining": None, "warning": None}
        try:
            issued_ts = float(issued_raw)
            age_days = (time.time() - issued_ts) / 86400.0
            remaining = max(0, int(60 - age_days))
            warning = "Standard LinkedIn OAuth tokens expire in <=7 days; re-authenticate soon." if remaining <= 7 else None
            return {"configured": bool(self.access_token), "days_remaining": remaining, "warning": warning}
        except Exception:
            return {"configured": bool(self.access_token), "days_remaining": None, "warning": None}

    def publish_post(
        self,
        text: str,
        author_urn: Optional[str] = None,
        dry_run: bool = False,
        traceparent: Optional[str] = None,
    ) -> Dict[str, Any]:
        author = author_urn or self.author_urn
        payload = {
            "author": author,
            "commentary": text,
            "visibility": "PUBLIC",
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        }

        if dry_run or not self.access_token:
            return {
                "status": "published_dry_run",
                "backend": "official_api",
                "api_version": self.api_version,
                "author": author,
                "urn": f"urn:li:share:{uuid.uuid4().hex[:12]}",
                "message": "Simulated Official LinkedIn Posts API call (configure LINKEDIN_ACCESS_TOKEN for live dispatch).",
            }

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Linkedin-Version": self.api_version,
            "X-Restli-Protocol-Version": "2.0.0",
            "Content-Type": "application/json",
        }
        if traceparent:
            headers["traceparent"] = traceparent

        try:
            resp = requests.post(
                self.BASE_URL,
                headers=headers,
                json=payload,
                allow_redirects=False,
                timeout=20,
            )
            if resp.status_code in (429, 999) or resp.is_redirect or (300 <= resp.status_code < 400):
                if self.guardrails:
                    self.guardrails.trip_circuit_breaker(f"LinkedIn API returned HTTP {resp.status_code}")
                return {
                    "status": "circuit_open",
                    "http_status": resp.status_code,
                    "message": f"Circuit breaker tripped on LinkedIn HTTP {resp.status_code}.",
                }
            if resp.status_code in (200, 201):
                restli_id = resp.headers.get("x-restli-id", f"urn:li:share:{uuid.uuid4().hex[:10]}")
                return {
                    "status": "success",
                    "backend": "official_api",
                    "api_version": self.api_version,
                    "urn": restli_id,
                    "author": author,
                }
            return {
                "status": "error",
                "http_status": resp.status_code,
                "message": f"LinkedIn API HTTP {resp.status_code}: {resp.text[:300]}",
            }
        except requests.RequestException as exc:
            return {"status": "error", "message": str(exc)}
