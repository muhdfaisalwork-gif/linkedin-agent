import uuid
from typing import Dict, Any, List
from pydantic import BaseModel
from core.db.database import get_connection
from core.llm.client import OpenRouterClient
from core.rules.rules_engine import MASTER_WRITING_SYSTEM_PROMPT
from core.brain.memory_store import TieredMemoryStore


class EvaluationMetrics(BaseModel):
    workflow: str
    hypothesis: str
    impressions_72h: int = 0
    reply_rate: float = 0.0
    profile_views: int = 0
    interview_invites: int = 0


class ReflexionEvaluator:
    """
    Implements Verbal Reinforcement Learning (Shinn et al., 2023).
    Evaluates delayed 24h-72h LinkedIn outcomes against the original hypothesis without weight updates.
    """

    def __init__(self, memory: TieredMemoryStore | None = None):
        self.memory = memory or TieredMemoryStore()

    def evaluate_and_reflect(self, metrics: EvaluationMetrics) -> str:
        if metrics.reply_rate < 0.10 and metrics.workflow == "outreach":
            critique = (
                f"REFLEXION CRITIQUE [{metrics.workflow}]: Reply rate {metrics.reply_rate:.1%} fell below "
                f"15% target for hypothesis '{metrics.hypothesis}'. Prune pitch-heavy opening lines; "
                f"anchor next outreach cycle on a concrete technical bottleneck."
            )
        elif metrics.impressions_72h < 1000 and metrics.workflow == "daily_post":
            critique = (
                f"REFLEXION CRITIQUE [{metrics.workflow}]: 72h impressions ({metrics.impressions_72h}) "
                f"underperformed hypothesis '{metrics.hypothesis}'. Lead with architecture tradeoffs "
                f"or benchmark numbers in line 1."
            )
        else:
            critique = (
                f"REFLEXION CRITIQUE [{metrics.workflow}]: Strong outcome (reply_rate={metrics.reply_rate:.1%}, "
                f"views={metrics.profile_views}). Promote pattern '{metrics.hypothesis}' into Skill Library."
            )
            self.memory.save_skill(
                skill_name=f"promoted_{metrics.workflow}",
                workflow_type=metrics.workflow,
                template_body=metrics.hypothesis,
                success_rate=min(0.99, max(0.85, metrics.reply_rate or 0.90)),
            )

        event_id = f"reflexion-{uuid.uuid4().hex[:10]}"
        self.memory.log_episode(
            event_id=event_id,
            event_type="reflexion_critique",
            content=critique,
            metadata=metrics.model_dump(),
            importance=0.95,
        )
        return critique


class Reflector:
    """Evaluates post performance history and evolves agent strategy."""

    def __init__(self, llm: OpenRouterClient):
        self.llm = llm

    def run_reflection_cycle(self) -> Dict[str, Any]:
        conn = get_connection()
        cursor = conn.cursor()

        # Fetch recent posts with analytics
        cursor.execute('''
            SELECT p.id, p.topic, p.hook_formula, p.content,
                   COALESCE(MAX(a.impressions), 0) as impressions,
                   COALESCE(MAX(a.likes), 0) as likes,
                   COALESCE(MAX(a.comments), 0) as comments,
                   COALESCE(MAX(a.reposts), 0) as reposts
            FROM posts p
            LEFT JOIN post_analytics a ON p.id = a.post_id
            GROUP BY p.id
            ORDER BY p.id DESC LIMIT 15
        ''')
        recent_posts = cursor.fetchall()

        if not recent_posts:
            conn.close()
            return {
                "status": "skipped",
                "title": "Reflection Notice",
                "message": "No published posts available for reflection yet. Draft and publish a post or simulate metrics first."
            }

        posts_summary = []
        for p in recent_posts:
            posts_summary.append(
                f"- Post #{p['id']} [{p['hook_formula']}]: \"{p['topic']}\" | "
                f"{p['impressions']} views, {p['likes']} likes, {p['comments']} comments, {p['reposts']} shares."
            )

        prompt = f"""You are the cognitive self-reflection engine of an autonomous LinkedIn builder agent.
Review these recent post performance records:
{chr(10).join(posts_summary)}

Analyze:
1. Which hook formulas or formats generated the strongest discussion and engagement?
2. Which angles fell flat or had high impression-to-engagement drop-off?
3. What 2 concrete adjustments should the agent make to future drafts?

Respond in concise, plain human sentences. Do not use corporate buzzwords."""

        try:
            reflection_text = self.llm.generate_text(
                prompt,
                system_prompt="You are a senior content engineer evaluating empirical social performance data."
            )

            title = f"Evolution Reflection Cycle - {len(recent_posts)} Posts Analyzed"
            cursor.execute('''
                INSERT INTO reflections (title, learnings, strategy_shifts)
                VALUES (?, ?, ?)
            ''', (title, reflection_text, "Evolved heuristic weights based on empirical engagement."))
            conn.commit()
            conn.close()

            return {
                "status": "success",
                "title": title,
                "analysis": reflection_text
            }
        except Exception as e:
            conn.close()
            return {"status": "error", "message": str(e)}

    def get_reflection_history(self) -> List[Dict[str, Any]]:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM reflections ORDER BY created_at DESC LIMIT 20")
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]
