"""Conservative Contextual Bandit (Kazerouni et al.) to mitigate Winner's Curse on small LinkedIn sample sizes."""
import math
from typing import Any, Dict, List, Optional


class ConservativeBandit:
    """
    Picks among bounded hook formulas / post formats while preventing premature lock-in to noisy winners.
    Falls back to the verified baseline arm whenever an experimental arm's sample count is below
    min_samples or its conservative lower confidence bound drops below (1 - alpha) * baseline_reward.
    """

    def __init__(self, baseline_arm: str = "F7", min_samples: int = 5, alpha: float = 0.15):
        self.baseline_arm = baseline_arm
        self.min_samples = max(1, min_samples)
        self.alpha = alpha

    def select_arm(self, arms: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Each item in `arms` expects keys: formula_code (or arm), avg_engagement_rate, usage_count, weight.
        Returns {"selected_arm": ..., "used_baseline_fallback": bool, "reason": ...}.
        """
        if not arms:
            return {
                "selected_arm": self.baseline_arm,
                "used_baseline_fallback": True,
                "reason": "No arm telemetry available; defaulting to verified baseline.",
            }

        baseline_entry = next((a for a in arms if a.get("formula_code") == self.baseline_arm), None)
        baseline_reward = (
            float(baseline_entry.get("avg_engagement_rate") or baseline_entry.get("weight") or 1.4)
            if baseline_entry
            else 1.4
        )
        floor = (1.0 - self.alpha) * baseline_reward

        best_candidate: Optional[Dict[str, Any]] = None
        best_lcb = -1.0

        for arm in arms:
            code = arm.get("formula_code", "")
            n = int(arm.get("usage_count") or 0)
            mean_reward = float(arm.get("avg_engagement_rate") or 0.0)
            if n < self.min_samples:
                continue
            # Conservative Lower Confidence Bound
            margin = math.sqrt(2.0 / n)
            lcb = mean_reward - margin
            if lcb >= floor and lcb > best_lcb:
                best_lcb = lcb
                best_candidate = arm

        if best_candidate:
            return {
                "selected_arm": best_candidate["formula_code"],
                "used_baseline_fallback": False,
                "lcb_score": round(best_lcb, 3),
                "baseline_floor": round(floor, 3),
                "reason": f"Experimental arm {best_candidate['formula_code']} cleared conservative LCB floor with {best_candidate.get('usage_count')} samples.",
            }

        return {
            "selected_arm": self.baseline_arm,
            "used_baseline_fallback": True,
            "baseline_floor": round(floor, 3),
            "reason": f"Insufficient samples (<{self.min_samples}) or below conservative floor; safely returning baseline {self.baseline_arm}.",
        }
