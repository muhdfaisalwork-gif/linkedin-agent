"""
Compliant Public ATS Job Board Poller (Greenhouse & Lever public JSON feeds).
Replaces brittle login-walled LinkedIn job scraping with direct employer ATS boards,
protected by SSRF URL guards and Dual-LLM text sanitization.
"""
from typing import Any, Dict, List, Optional
import requests

from core.security.url_guard import validate_external_url
from core.security.quarantine import QuarantinedParser


class PublicATSPoller:
    """Fetches and deterministically filters job listings from public ATS endpoints."""

    def __init__(self) -> None:
        self.parser = QuarantinedParser()

    @staticmethod
    def _filter_jobs(
        jobs: List[Dict[str, Any]],
        required_keywords: Optional[List[str]] = None,
        remote_only: bool = False,
    ) -> List[Dict[str, Any]]:
        reqs = [k.lower().strip() for k in (required_keywords or []) if k.strip()]
        filtered: List[Dict[str, Any]] = []
        for job in jobs:
            blob = f"{job.get('title', '')} {job.get('location', '')} {job.get('description', '')}".lower()
            if remote_only and "remote" not in blob:
                continue
            if reqs and not any(r in blob for r in reqs):
                continue
            filtered.append(job)
        return filtered

    def poll_greenhouse_board(
        self,
        board_token: str,
        required_keywords: Optional[List[str]] = None,
        remote_only: bool = False,
        timeout: int = 8,
    ) -> Dict[str, Any]:
        safe_token = "".join(ch for ch in (board_token or "").strip() if ch.isalnum() or ch in ("-", "_"))
        if not safe_token:
            return {"status": "error", "message": "Invalid Greenhouse board token."}

        url = f"https://boards-api.greenhouse.io/v1/boards/{safe_token}/jobs?content=true"
        ok, validated = validate_external_url(url, allow_linkedin=False)
        if not ok:
            return {"status": "error", "message": validated}

        try:
            resp = requests.get(validated, timeout=timeout, headers={"User-Agent": "LinkedInNexusAgent/1.0"})
            if resp.status_code != 200:
                return {"status": "error", "message": f"Greenhouse API returned HTTP {resp.status_code}", "jobs": []}
            data = resp.json()
            raw_jobs = data.get("jobs", []) if isinstance(data, dict) else []
            normalized = []
            for j in raw_jobs[:50]:
                cjdm = self.parser.parse_job_description(
                    j.get("content", ""),
                    role_title=j.get("title", ""),
                    company=safe_token,
                )
                normalized.append({
                    "job_id": f"gh-{j.get('id')}",
                    "source": "greenhouse",
                    "company": safe_token,
                    "title": cjdm["role_title"],
                    "location": (j.get("location") or {}).get("name", ""),
                    "url": j.get("absolute_url", ""),
                    "requirements": cjdm["requirements"],
                    "remote_policy": cjdm["remote_policy"],
                    "injection_detected": cjdm["injection_detected"],
                    "description": (j.get("content") or "")[:1000],
                })
            matched = self._filter_jobs(normalized, required_keywords=required_keywords, remote_only=remote_only)
            return {"status": "success", "source": "greenhouse", "total_scanned": len(normalized), "jobs": matched}
        except Exception as exc:
            return {"status": "error", "message": str(exc), "jobs": []}

    def poll_lever_board(
        self,
        company_slug: str,
        required_keywords: Optional[List[str]] = None,
        remote_only: bool = False,
        timeout: int = 8,
    ) -> Dict[str, Any]:
        safe_slug = "".join(ch for ch in (company_slug or "").strip() if ch.isalnum() or ch in ("-", "_"))
        if not safe_slug:
            return {"status": "error", "message": "Invalid Lever company slug."}

        url = f"https://api.lever.co/v0/postings/{safe_slug}?mode=json"
        ok, validated = validate_external_url(url, allow_linkedin=False)
        if not ok:
            return {"status": "error", "message": validated}

        try:
            resp = requests.get(validated, timeout=timeout, headers={"User-Agent": "LinkedInNexusAgent/1.0"})
            if resp.status_code != 200:
                return {"status": "error", "message": f"Lever API returned HTTP {resp.status_code}", "jobs": []}
            raw_jobs = resp.json()
            if not isinstance(raw_jobs, list):
                raw_jobs = []
            normalized = []
            for j in raw_jobs[:50]:
                desc = j.get("descriptionPlain", "") or j.get("description", "")
                cjdm = self.parser.parse_job_description(
                    desc,
                    role_title=j.get("text", ""),
                    company=safe_slug,
                )
                cats = j.get("categories") or {}
                normalized.append({
                    "job_id": f"lever-{j.get('id')}",
                    "source": "lever",
                    "company": safe_slug,
                    "title": cjdm["role_title"],
                    "location": cats.get("location", ""),
                    "url": j.get("hostedUrl", ""),
                    "requirements": cjdm["requirements"],
                    "remote_policy": cjdm["remote_policy"],
                    "injection_detected": cjdm["injection_detected"],
                    "description": desc[:1000],
                })
            matched = self._filter_jobs(normalized, required_keywords=required_keywords, remote_only=remote_only)
            return {"status": "success", "source": "lever", "total_scanned": len(normalized), "jobs": matched}
        except Exception as exc:
            return {"status": "error", "message": str(exc), "jobs": []}

    def poll_jobs(
        self,
        provider: str = "sample",
        board: str = "",
        required_keywords: Optional[List[str]] = None,
        remote_only: bool = False,
    ) -> Dict[str, Any]:
        """Unified entrypoint supporting live Greenhouse, live Lever, or curated sample ATS fixtures."""
        prov = (provider or "sample").lower().strip()
        if prov == "greenhouse" and board:
            return self.poll_greenhouse_board(board, required_keywords=required_keywords, remote_only=remote_only)
        if prov == "lever" and board:
            return self.poll_lever_board(board, required_keywords=required_keywords, remote_only=remote_only)

        # Sample deterministic ATS fixture for offline/local evaluation
        sample_listings = [
            {
                "job_id": "ats-sample-1",
                "source": "sample_ats",
                "company": "Aether Systems",
                "title": "Staff AI Systems Engineer (Python / Distributed Systems)",
                "location": "Remote",
                "url": "https://boards.greenhouse.io/aether/jobs/1",
                "requirements": ["Python", "FastAPI", "SQLite", "AI Agents", "Distributed Systems", "REST API"],
                "remote_policy": "remote",
                "description": "Remote Staff AI Systems Engineer building low-latency Python FastAPI agent runtimes and SQLite telemetry.",
            },
            {
                "job_id": "ats-sample-2",
                "source": "sample_ats",
                "company": "Vortex Telephony",
                "title": "Lead Real-Time Voice AI Architect",
                "location": "Remote (US/Global)",
                "url": "https://jobs.lever.co/vortex/2",
                "requirements": ["Python", "WebRTC", "Telephony", "LLM", "AI Agents", "Linux"],
                "remote_policy": "remote",
                "description": "Remote Voice AI Architect owning sub-500ms WebRTC conversational agents and SIP routing.",
            },
        ]
        matched = self._filter_jobs(sample_listings, required_keywords=required_keywords, remote_only=remote_only)
        return {"status": "success", "source": "sample_ats", "total_scanned": len(sample_listings), "jobs": matched}
