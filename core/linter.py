"""Anti-slop voice linter for GitHub SEO Agent launch copy and README pitches."""
import re
from typing import Any, Dict, List

BANNED_BUZZWORDS = [
    "delve into",
    "delve",
    "game-changer",
    "revolutionary",
    "groundbreaking",
    "unleash",
    "unlock the power",
    "tapestry",
    "synergy",
    "paradigm shift",
    "thrilled to announce",
    "in today's fast-paced",
    "ever-evolving landscape",
    "pivotal",
]

PLAIN_VERBS = {
    r"\butilize\b": "use",
    r"\butilizing\b": "using",
    r"\bleverage\b": "use",
    r"\bleveraging\b": "using",
    r"\bfacilitate\b": "help",
    r"\bseamless\b": "direct",
    r"\brobust\b": "tested",
    r"\binnovative\b": "new",
    r"\bcutting-edge\b": "modern",
}


class AntiSlopLinter:
    """Strips generic AI buzzwords, inflated adjectives, and em-dash overuse from developer copy."""

    @staticmethod
    def lint_and_clean(text: str) -> Dict[str, Any]:
        cleaned = (text or "").strip()
        violations: List[str] = []

        for phrase in BANNED_BUZZWORDS:
            pat = re.compile(re.escape(phrase), re.IGNORECASE)
            if pat.search(cleaned):
                violations.append(f"Removed banned phrase: '{phrase}'")
                cleaned = pat.sub("", cleaned)

        for pat_str, repl in PLAIN_VERBS.items():
            if re.search(pat_str, cleaned, re.IGNORECASE):
                cleaned = re.sub(pat_str, repl, cleaned, flags=re.IGNORECASE)

        cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()

        em_dashes = cleaned.count("—")
        if em_dashes > 2:
            violations.append(f"Normalized excess em-dashes ({em_dashes} > 2)")
            while cleaned.count("—") > 2:
                cleaned = cleaned.replace("—", ",", 1)

        score = max(0, 100 - (len(violations) * 10))
        return {
            "passed": len(violations) == 0 and len(cleaned) > 0,
            "cleaned_text": cleaned,
            "violations": violations,
            "score": score,
        }
