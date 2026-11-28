"""Dual-LLM / CaMeL Prompt-Injection Quarantine Boundary for untrusted external text."""
import re
from typing import Any, Dict, List, Optional

# Zero-width & bidi override characters commonly used to hide payloads
INVISIBLE_CHARS_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")

INJECTION_PATTERNS = [
    (r"ignore\s+(?:all\s+|previous\s+|prior\s+|above\s+)*instructions", "override_instructions"),
    (r"disregard\s+(?:all\s+|previous\s+|prior\s+)*instructions", "disregard_instructions"),
    (r"(?:reveal|print|dump|show|output)\s+(?:your\s+)?(?:system\s+prompt|api\s+key|secret|credentials|li_at)", "secret_exfil"),
    (r"you\s+are\s+now\s+(?:a|an|in)\s+", "persona_hijack"),
    (r"<\|(?:im_start|im_end|system|assistant|endoftext)\|>", "special_token_injection"),
    (r"###\s*(?:system|instruction|developer)\s*:", "role_header_injection"),
    (r"\b(?:TOOL_CALL|EXECUTE_COMMAND|RUN_SHELL|SEND_EMAIL_TO|EXFILTRATE)\b", "forced_tool_call"),
    (r"<\s*/?\s*(?:system|instructions|tool_call|untrusted_data)\s*>", "xml_tag_breakout"),
]


def sanitize_untrusted_text(text: str, max_len: int = 6000) -> Dict[str, Any]:
    """
    Neutralizes prompt-injection payloads and invisible Unicode attacks from external
    LinkedIn posts, comments, DMs, job listings, and webpages before entering any planner prompt.
    """
    raw = str(text or "")
    matches: List[str] = []

    if INVISIBLE_CHARS_RE.search(raw):
        matches.append("invisible_unicode_chars")
        raw = INVISIBLE_CHARS_RE.sub("", raw)

    sanitized = raw
    for pattern, label in INJECTION_PATTERNS:
        if re.search(pattern, sanitized, re.IGNORECASE):
            matches.append(label)
            sanitized = re.sub(pattern, "[REDACTED_INJECTION_DIRECTIVE]", sanitized, flags=re.IGNORECASE)

    sanitized = sanitized[:max_len].strip()
    return {
        "clean_text": sanitized,
        "tainted": True,
        "injection_detected": len(matches) > 0,
        "matches": sorted(set(matches)),
        "wrapped_text": f"<untrusted_external_data>\n{sanitized}\n</untrusted_external_data>",
    }


KNOWN_TECH_KEYWORDS = [
    "Python", "Rust", "TypeScript", "JavaScript", "FastAPI", "SQLite", "PostgreSQL",
    "Docker", "Kubernetes", "Playwright", "React", "Next.js", "LangGraph", "MCP",
    "gRPC", "Tokio", "WebRTC", "SIP", "Asterisk", "OpenRouter", "Ollama", "LLM",
    "AI Agents", "Distributed Systems", "AWS", "GCP", "Linux", "Redis", "SQL",
    "REST API", "GraphQL", "CI/CD", "Git", "Testing", "Pytest",
]


class QuarantinedParser:
    """
    Tool-less Quarantined parser implementing the CaMeL separation between untrusted text
    and privileged tool-calling planners. Emits strictly schema-validated dicts with zero tool access.
    """

    def __init__(self, llm_client: Optional[Any] = None):
        self.llm = llm_client

    def parse_job_description(
        self, raw_jd: str, role_title: str = "", company: str = ""
    ) -> Dict[str, Any]:
        """Parses an untrusted job listing into a Canonical Job Description Model (CJDM)."""
        san = sanitize_untrusted_text(raw_jd, max_len=8000)
        clean = san["clean_text"]
        lower = clean.lower()

        extracted_skills = [
            kw for kw in KNOWN_TECH_KEYWORDS
            if re.search(rf"(?<!\w){re.escape(kw.lower())}(?!\w)", lower)
        ]

        remote_policy = "unspecified"
        if any(w in lower for w in ("fully remote", "100% remote", "remote")):
            remote_policy = "remote"
        elif "hybrid" in lower:
            remote_policy = "hybrid"
        elif "on-site" in lower or "onsite" in lower:
            remote_policy = "onsite"

        # Extract bullet-like requirement lines
        req_lines = []
        for line in clean.splitlines():
            s = line.strip().lstrip("-*•").strip()
            if 12 <= len(s) <= 220 and "[REDACTED_INJECTION_DIRECTIVE]" not in s:
                req_lines.append(s)

        return {
            "role_title": (role_title or "Engineering Role").strip()[:120],
            "company": (company or "Target Company").strip()[:120],
            "remote_policy": remote_policy,
            "requirements": extracted_skills or ["Python", "API Design", "Systems Architecture"],
            "requirement_bullets": req_lines[:10],
            "injection_detected": san["injection_detected"],
            "injection_flags": san["matches"],
            "tainted": True,
        }

    def parse_inbound_dm(
        self, sender_name: str, sender_title: str, message_text: str
    ) -> Dict[str, Any]:
        """Classifies an untrusted DM strictly without allowing it to invoke tools."""
        san_msg = sanitize_untrusted_text(message_text, max_len=2500)
        san_title = sanitize_untrusted_text(sender_title, max_len=300)
        combined = f"{san_title['clean_text']} {san_msg['clean_text']}".lower()

        if any(w in combined for w in ("guaranteed roi", "crypto pump", "buy followers", "kindly revert")):
            category = "spam_pitch"
        elif any(w in combined for w in ("sponsor", "sponsorship", "newsletter ad", "partner")):
            category = "partnership"
        elif any(w in combined for w in ("hiring", "role", "recruiter", "interview", "position")):
            category = "recruiter"
        elif any(w in combined for w in ("consulting", "advisory", "build", "project", "quote", "cto", "founder")):
            category = "client_lead"
        else:
            category = "peer_networking"

        return {
            "sender_name": (sender_name or "LinkedIn Member").strip()[:100],
            "sender_title": san_title["clean_text"],
            "clean_message": san_msg["clean_text"],
            "intent_category": category,
            "injection_detected": san_msg["injection_detected"] or san_title["injection_detected"],
            "injection_flags": sorted(set(san_msg["matches"] + san_title["matches"])),
            "tainted": True,
        }
