import sys
import os
import json
import hashlib
import traceback
from typing import Dict, Any, List, Optional

# Ensure project root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from core.db.database import init_db
from core.llm.client import UniversalLLMClient
from core.brain.brain import BrainManager
from core.skills.post_writer import PostWriter
from core.skills.comment_drafter import CommentDrafter
from core.skills.reply_handler import ReplyHandler
from core.reach.feed_engine import ReachFeedEngine
from core.reach.reader import ReachReader
from core.linkedin.browser_agent import LinkedInBrowserAgent

class LinkedInNexusMCPServer:
    """
    JSON-RPC 2.0 Stdio MCP Server for LinkedIn Nexus Agent.
    Implements the standard Model Context Protocol (2024-11-05).
    """

    def __init__(self):
        init_db()
        self.llm = UniversalLLMClient()
        self.brain = BrainManager()
        self.browser_agent = LinkedInBrowserAgent()
        self.post_writer = PostWriter(self.llm, self.brain)
        self.comment_drafter = CommentDrafter(self.llm, self.brain)
        self.reply_handler = ReplyHandler(self.llm, self.brain)
        self.feed_engine = ReachFeedEngine(self.browser_agent)
        self.reader = ReachReader(self.browser_agent)

    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": "draft_linkedin_post",
                "description": "Drafts a high-impact LinkedIn post strictly adhering to the 82 Humanizer Rules, grounded in verified Story Bank receipts (Sultrix Trade OS, Shadow Stream, etc.) with mobile spacing and no AI tells.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "topic": {
                            "type": "string",
                            "description": "Topic or core premise of the post (e.g. 'How we reduced order routing latency to 420ms')."
                        },
                        "hook_formula": {
                            "type": "string",
                            "description": "Optional 2026 hook formula code (e.g. F7 for Contrast/Pivot, F10 for Ledger, F1 for Polarizing Stance). Defaults to optimal weight.",
                            "default": "F7"
                        },
                        "founder_angle": {
                            "type": "string",
                            "description": "Optional founder angle code (e.g. A5 for Raw Architecture, A1 for Anti-Consensus).",
                            "default": "A5"
                        },
                        "target_length": {
                            "type": "string",
                            "enum": ["short", "medium", "long"],
                            "description": "Target length of post (short: <150 words, medium: 150-250 words, long: 250-400 words).",
                            "default": "medium"
                        },
                        "image_type": {
                            "type": "string",
                            "enum": ["none", "quote_card", "ledger_table", "receipt_screenshot", "polaroid_diagram"],
                            "description": "Type of visual asset to generate alongside post.",
                            "default": "none"
                        }
                    },
                    "required": ["topic"]
                }
            },
            {
                "name": "scan_linkedin_feed",
                "description": "Uses Agent Reach visual eyes to scan the live LinkedIn feed, extract recent creator posts, authors, reaction counts, and comments.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of feed posts to extract (1-10).",
                            "default": 5
                        }
                    }
                }
            },
            {
                "name": "inspect_linkedin_url",
                "description": "Reads and analyzes any LinkedIn post, profile, or external tech article via dual-backend (Jina Reader + Browser DOM) and generates strategic founder commentary angles.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "url": {
                            "type": "string",
                            "description": "Full URL of the LinkedIn post, profile, or web article to inspect."
                        }
                    },
                    "required": ["url"]
                }
            },
            {
                "name": "reply_to_comment",
                "description": "Drafts a natural, human-like comment reply using the 82 rules and cognitive brain facts, avoiding generic 'Thanks for sharing' praise.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "post_context": {
                            "type": "string",
                            "description": "Context or snippet of the original post."
                        },
                        "comment_text": {
                            "type": "string",
                            "description": "The commenter's text to respond to."
                        },
                        "author_name": {
                            "type": "string",
                            "description": "Name of commenter.",
                            "default": "LinkedIn Member"
                        }
                    },
                    "required": ["post_context", "comment_text"]
                }
            },
            {
                "name": "get_story_bank_receipts",
                "description": "Retrieves verified builder receipts, metrics, and project history from the Cognitive Brain (Sultrix Trade OS, Shadow Stream, Shadow Voice, CRM, Raulf International) to ground statements in real proof.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Optional search term (e.g. 'trading', 'video', 'streaming', 'latency')."
                        }
                    }
                }
            },
            {
                "name": "publish_linkedin_post",
                "description": "Publishes a post with optional image to LinkedIn via the active execution backend (browser automation or Publora API).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "content": {
                            "type": "string",
                            "description": "Final post text to publish."
                        },
                        "image_path": {
                            "type": "string",
                            "description": "Optional local filesystem path to an image to attach."
                        }
                    },
                    "required": ["content"]
                }
            },
            {
                "name": "check_agent_status",
                "description": "Returns current agent health, active LLM provider (Ollama, OpenAI, Claude, Gemini, OpenRouter), and LinkedIn session authentication status.",
                "inputSchema": {
                    "type": "object",
                    "properties": {}
                }
            },
            {
                "name": "audit_github_seo",
                "description": "Audits LinkedIn Nexus Agent repository discoverability, ranking factors, keyword density, and returns a 0-100 GitHub SEO health score.",
                "inputSchema": {
                    "type": "object",
                    "properties": {}
                }
            },
            {
                "name": "generate_github_launch_pack",
                "description": "Generates tailored viral launch copy for Hacker News (Show HN), Reddit (r/LocalLLaMA, r/selfhosted), Twitter/X thread, or GitHub Release notes.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "channel": {
                            "type": "string",
                            "enum": ["all", "hacker_news", "reddit_localllama", "reddit_selfhosted", "twitter_thread", "release_notes"],
                            "description": "Target community channel for launch promotion.",
                            "default": "all"
                        },
                        "use_ai": {
                            "type": "boolean",
                            "description": "Use OpenRouter free models (Gemma 4 / Nemotron) for AI synthesis.",
                            "default": False
                        },
                        "angle": {
                            "type": "string",
                            "description": "Custom angle or hook to emphasize (e.g. offline privacy, local Ollama)."
                        },
                        "model": {
                            "type": "string",
                            "description": "OpenRouter model identifier (defaults to google/gemma-4-31b-it:free)."
                        }
                    }
                }
            },
            {
                "name": "list_hitl_approvals",
                "description": "Lists pending Tier-3 high-risk outbound intents paused in the Human-in-the-Loop approval queue.",
                "inputSchema": {"type": "object", "properties": {}}
            },
            {
                "name": "review_hitl_intent",
                "description": "Approves or rejects a queued Tier-3 HITL intent by intent_id with SHA-256 verification.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "intent_id": {"type": "string", "description": "Pending HITL intent ID"},
                        "approved": {"type": "boolean", "description": "True to approve & dispatch, False to reject"},
                        "edited_text": {"type": "string", "description": "Optional human edit before dispatch"}
                    },
                    "required": ["intent_id", "approved"]
                }
            },
            {
                "name": "tailor_cv_for_job",
                "description": "Matches Master CV (CRDM) against a job description (CJDM) with Story Bank receipt verification and ATS-safe Markdown output.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "role_title": {"type": "string", "description": "Target role title"},
                        "job_description": {"type": "string", "description": "Job listing text or requirements"},
                        "company": {"type": "string", "description": "Target company name"}
                    },
                    "required": ["role_title", "job_description"]
                }
            },
            {
                "name": "audit_profile_alignment",
                "description": "Audits LinkedIn Headline, About, and Skills against recent posts, Story Bank receipts, and a target role.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "current_headline": {"type": "string", "description": "Current LinkedIn headline"},
                        "current_about": {"type": "string", "description": "Current LinkedIn About text"},
                        "target_role": {"type": "string", "description": "Target role or buyer focus"}
                    },
                    "required": ["current_headline"]
                }
            },
            {
                "name": "list_linked_agents",
                "description": "Lists all external agents registered in the LinkedIn Nexus External Agent Hub (MCP HTTP/Stdio, A2A, Webhooks).",
                "inputSchema": {"type": "object", "properties": {}}
            },
            {
                "name": "register_external_agent",
                "description": "Links an external AI agent (MCP HTTP, MCP Stdio, A2A, or Webhook/REST) so LinkedIn Nexus can invoke it.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "agent_id": {"type": "string", "description": "Unique agent slug"},
                        "name": {"type": "string", "description": "Display name"},
                        "protocol": {"type": "string", "enum": ["mcp_http", "mcp_stdio", "a2a", "webhook_rest"]},
                        "endpoint": {"type": "string", "description": "Endpoint URL or JSON argv array for mcp_stdio"},
                        "allow_localhost": {"type": "boolean", "default": False}
                    },
                    "required": ["agent_id", "name", "protocol", "endpoint"]
                }
            },
            {
                "name": "discover_agent_tools",
                "description": "Discovers tools or A2A skills from a registered external agent and pins its SHA-256 manifest hash.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "agent_id": {"type": "string", "description": "Registered agent_id"}
                    },
                    "required": ["agent_id"]
                }
            },
            {
                "name": "invoke_external_agent",
                "description": "Invokes a tool, A2A skill, or webhook on a linked external agent with Dual-LLM Quarantine protection.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "agent_id": {"type": "string", "description": "Registered agent_id"},
                        "tool": {"type": "string", "description": "Remote tool or A2A skill name"},
                        "arguments": {"type": "object", "description": "Arguments dictionary"}
                    },
                    "required": ["agent_id", "tool"]
                }
            }
        ]

    def get_tool_manifest_hash(self) -> str:
        """Computes a canonical SHA-256 hash of all MCP tool schemas to detect MCPTox rug-pulls."""
        canonical = json.dumps(self.get_tool_definitions(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def verify_tool_manifest(self, expected_hash: Optional[str] = None) -> Dict[str, Any]:
        current = self.get_tool_manifest_hash()
        pinned = expected_hash or os.getenv("MCP_MANIFEST_SHA256") or current
        return {
            "verified": current == pinned,
            "current_hash": current,
            "expected_hash": pinned,
        }

    def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        if tool_name == "draft_linkedin_post":
            topic = arguments.get("topic", "")
            hook = arguments.get("hook_formula", "F7")
            angle = arguments.get("founder_angle", "A5")
            length = arguments.get("target_length", "medium")
            image_type = arguments.get("image_type", "none")
            res = self.post_writer.draft_post(
                topic=topic,
                hook_code=hook,
                founder_angle_code=angle,
                target_length=length,
                visual_type=image_type
            )
            audit = res.get("audit", {})
            return (
                f"### Drafted LinkedIn Post (Flesch Score: {audit.get('score', 0)}/100):\n\n"
                f"{res.get('content', '')}\n\n"
                f"---\n"
                f"**Hook Formula**: {res.get('hook_formula')}\n"
                f"**Founder Angle**: {res.get('founder_angle')}\n"
                f"**82-Rule Audit**: {'✓ Compliant' if audit.get('is_compliant') else '⚠️ Minor Tells Detected'}\n"
                f"**Image Asset**: {res.get('image_url') or 'None'}"
            )

        elif tool_name == "scan_linkedin_feed":
            limit = int(arguments.get("limit", 5))
            res = self.feed_engine.scan_and_log_feed(limit=limit)
            if res.get("status") != "success":
                return f"Feed scan error: {res.get('message')}"
            posts = res.get("posts", [])
            lines = [f"### Scanned {len(posts)} LinkedIn Feed Updates:\n"]
            for idx, p in enumerate(posts[:limit], 1):
                lines.append(f"**{idx}. {p.get('author_name')}** ({p.get('author_headline', '')})")
                lines.append(f"Reactions: {p.get('reaction_count', 0)} | Comments: {p.get('comment_count', 0)}")
                lines.append(f"> {p.get('post_text', '')[:200]}...")
                lines.append("")
            return "\n".join(lines)

        elif tool_name == "inspect_linkedin_url":
            url = arguments.get("url", "")
            res = self.reader.read_url(url)
            if res.get("status") != "success":
                return f"Could not inspect URL: {res.get('message')}"
            title = res.get("title", "")
            content = res.get("content", "")
            # Synthesize quick summary
            analysis = self.llm.generate_text(
                f"Analyze this content for LinkedIn commentary angles. Identify core thesis, key stat, and contrarian founder angle:\n\n{content[:2000]}",
                temperature=0.3
            )
            return f"### Inspected: {title}\n**Backend**: {res.get('backend')}\n\n{analysis}"

        elif tool_name == "reply_to_comment":
            context = arguments.get("post_context", "")
            comment = arguments.get("comment_text", "")
            author = arguments.get("author_name", "LinkedIn Member")
            res = self.reply_handler.draft_reply(
                original_post=context,
                comment_text=comment,
                commenter_name=author
            )
            reply_str = res.get("reply_draft") or res.get("reply_text") or ""
            return (
                f"### Suggested Reply for {author}:\n\n"
                f"{reply_str}\n\n"
                f"**Intent**: {res.get('intent', 'general')}\n"
                f"**Reaction**: {res.get('suggested_reaction', 'LIKE')}"
            )

        elif tool_name == "get_story_bank_receipts":
            query = arguments.get("query", "")
            if query:
                stories = self.brain.get_relevant_stories(query)
            else:
                stories = self.brain.get_all_stories()
            lines = [f"### Verified Story Bank Receipts ({len(stories)} found):\n"]
            for s in stories:
                lines.append(f"• **{s['title']}** [{s['category']}] ({s['year_or_date']})")
                lines.append(f"  {s['detail']}")
                if s.get("metrics_receipts"):
                    lines.append(f"  *Metrics*: {s['metrics_receipts']}")
                if s.get("url"):
                    lines.append(f"  *Link*: {s['url']}")
                lines.append("")
            return "\n".join(lines)

        elif tool_name == "publish_linkedin_post":
            from core.linkedin.dispatcher import LinkedInDispatcher
            dispatcher = LinkedInDispatcher(browser_agent=self.browser_agent)
            content = arguments.get("content", "")
            image_path = arguments.get("image_path")
            res = dispatcher.publish_now(content=content, image_path=image_path)
            return f"Publish Status: {res.get('status')} - {res.get('message')}"

        elif tool_name == "check_agent_status":
            auth = self.browser_agent.is_authenticated()
            provider = self.llm.active_provider_name
            model = self.llm.current_model
            receipt_count = len(self.brain.get_all_stories())
            return (
                f"### LinkedIn Nexus Agent Status:\n"
                f"• Active LLM Provider: {provider.upper()} ({model})\n"
                f"• LinkedIn Session: {'✓ Authenticated' if auth else '⚠️ Not Connected'}\n"
                f"• Story Bank Receipts: {receipt_count} verified projects\n"
                f"• 82-Rule Writing Gate: ACTIVE\n"
                f"• Agent Reach Eyes: ACTIVE"
            )

        elif tool_name == "audit_github_seo":
            from core.seo.github_seo import LinkedInNexusGitHubSEO
            engine = LinkedInNexusGitHubSEO()
            audit = engine.audit_repository()
            lines = [
                f"### LinkedIn Nexus Agent — GitHub SEO Audit Score: {audit['score']}/100 (Grade: {audit['grade']})\n",
                "**Checklist Analysis**:"
            ]
            for c in audit["checklist"]:
                icon = "✓" if c["status"] == "pass" else ("⚠️" if c["status"] == "warning" else "✗")
                lines.append(f"- {icon} **{c['item']}**: {c['note']}")
            lines.append(f"\n**Recommended Topics**: {', '.join(audit['recommended_topics'])}")
            lines.append(f"\n**GitHub CLI Update Command**:\n`{audit['gh_cli_command']}`")
            return "\n".join(lines)

        elif tool_name == "generate_github_launch_pack":
            from core.seo.github_seo import LinkedInNexusGitHubSEO
            engine = LinkedInNexusGitHubSEO()
            channel = arguments.get("channel", "all")
            use_ai = arguments.get("use_ai", False)
            angle = arguments.get("angle", "")
            model = arguments.get("model", None)
            if use_ai:
                target_channel = channel if channel != "all" else "hacker_news"
                res = engine.generate_ai_launch_content(channel=target_channel, angle=angle, model=model)
                source_note = f" (Source: {res.get('source')}, Model: {res.get('model_used')})"
                return f"### LinkedIn Nexus Agent AI Launch Pack ({res.get('channel')}){source_note}:\n\n{res.get('content')}"
            else:
                packs = engine.generate_launch_pack(channel=channel)
                lines = [f"### LinkedIn Nexus Agent Launch Pack ({channel}):\n"]
                for ch, text in packs.items():
                    lines.append(f"#### Channel: {ch.upper()}\n{text}\n\n---\n")
                return "\n".join(lines)

        elif tool_name == "list_hitl_approvals":
            from core.guardrails.hitl_queue import HITLQueueManager
            pending = HITLQueueManager().list_pending()
            if not pending:
                return "No Tier-3 intents awaiting human approval."
            return "\n".join(
                f"- [{p['intent_id']}] {p['action_type']} -> {p['target']} (sha256={p['payload_sha256'][:12]}...)"
                for p in pending
            )

        elif tool_name == "review_hitl_intent":
            from core.linkedin.dispatcher import LinkedInDispatcher
            dispatcher = LinkedInDispatcher(browser_agent=self.browser_agent)
            review_res = dispatcher.hitl_queue.review_intent(
                intent_id=arguments.get("intent_id", ""),
                approved=bool(arguments.get("approved", False)),
                edited_text=arguments.get("edited_text"),
            )
            if review_res.get("status") == "approved":
                out = dispatcher.dispatch_approved_hitl_intent(review_res)
                return f"Approved & Dispatched: {json.dumps(out['dispatch_result'])}"
            return f"Review Result: {json.dumps(review_res)}"

        elif tool_name == "tailor_cv_for_job":
            from core.cv_engine.tailor import CVTailoringEngine
            cv_eng = CVTailoringEngine()
            cjdm = cv_eng.parse_job_description(
                arguments.get("job_description", ""),
                role_title=arguments.get("role_title", "Software Architect"),
                company=arguments.get("company", ""),
            )
            pkg = cv_eng.tailor_for_job(
                master_cv=None,
                job_id="mcp-job",
                role_title=cjdm["role_title"],
                job_requirements=cjdm["requirements"],
                company=cjdm["company"],
            )
            return f"Match Score: {pkg.match_score}%\n\n{pkg.ats_markdown}"

        elif tool_name == "audit_profile_alignment":
            from core.skills.profile_optimizer import ProfileOptimizer
            opt = ProfileOptimizer(self.llm, self.brain)
            res = opt.audit_profile_alignment(
                current_headline=arguments.get("current_headline", ""),
                current_about=arguments.get("current_about", ""),
                target_role=arguments.get("target_role", "AI & Systems Architect"),
            )
            return f"Alignment Score: {res['alignment_score']}/100\nSuggested Headline: {res['side_by_side_diff']['headline']['after']}"

        elif tool_name == "list_linked_agents":
            from core.agents.linker import ExternalAgentRegistry
            agents = ExternalAgentRegistry().list_agents()
            return json.dumps(agents, indent=2, ensure_ascii=False)

        elif tool_name == "register_external_agent":
            from core.agents.linker import ExternalAgentRegistry
            agent = ExternalAgentRegistry().register_agent(
                agent_id=arguments.get("agent_id", ""),
                name=arguments.get("name", ""),
                protocol=arguments.get("protocol", "mcp_http"),
                endpoint=arguments.get("endpoint", ""),
                allow_localhost=bool(arguments.get("allow_localhost", False)),
                description=arguments.get("description", ""),
            )
            return json.dumps(agent, indent=2, ensure_ascii=False)

        elif tool_name == "discover_agent_tools":
            from core.agents.linker import UniversalAgentBridge
            res = UniversalAgentBridge().discover(arguments.get("agent_id", ""))
            return json.dumps(res, indent=2, ensure_ascii=False)

        elif tool_name == "invoke_external_agent":
            from core.agents.linker import UniversalAgentBridge
            res = UniversalAgentBridge().invoke(
                agent_id=arguments.get("agent_id", ""),
                tool_or_skill=arguments.get("tool", ""),
                arguments=arguments.get("arguments") or {},
            )
            return json.dumps(res, indent=2, ensure_ascii=False)

        raise ValueError(f"Unknown tool: {tool_name}")

    def handle_request(self, req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        method = req.get("method")
        msg_id = req.get("id")

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {
                        "tools": {},
                        "prompts": {}
                    },
                    "serverInfo": {
                        "name": "linkedin-nexus-agent",
                        "version": "1.0.0"
                    }
                }
            }

        elif method == "notifications/initialized":
            return None

        elif method == "ping":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

        elif method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "tools": self.get_tool_definitions()
                }
            }

        elif method == "tools/call":
            params = req.get("params", {})
            name = params.get("name")
            arguments = params.get("arguments", {})
            try:
                result_text = self.execute_tool(name, arguments)
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": result_text
                            }
                        ]
                    }
                }
            except Exception as e:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "isError": True,
                        "content": [
                            {
                                "type": "text",
                                "text": f"Error executing tool {name}: {str(e)}\n{traceback.format_exc()}"
                            }
                        ]
                    }
                }

        elif method == "prompts/list":
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "prompts": [
                        {
                            "name": "founder_post_from_idea",
                            "description": "Transforms a raw thought into a high-engagement 82-rule LinkedIn post grounded in real numbers.",
                            "arguments": [
                                {"name": "idea", "description": "Raw thought, metric, or event", "required": True}
                            ]
                        },
                        {
                            "name": "audit_draft",
                            "description": "Audits a LinkedIn draft against the 82 Humanizer Rules and reports banned words, cadence, and Flesch score.",
                            "arguments": [
                                {"name": "draft", "description": "LinkedIn draft text to audit", "required": True}
                            ]
                        }
                    ]
                }
            }

        elif method == "prompts/get":
            params = req.get("params", {})
            name = params.get("name")
            args = params.get("arguments", {})
            if name == "founder_post_from_idea":
                idea = args.get("idea", "")
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "description": "Founder post draft prompt",
                        "messages": [
                            {
                                "role": "user",
                                "content": {
                                    "type": "text",
                                    "text": f"Use draft_linkedin_post to write an 82-rule compliant post about this idea: {idea}"
                                }
                            }
                        ]
                    }
                }
            elif name == "audit_draft":
                draft = args.get("draft", "")
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "description": "Audit draft against 82 Humanizer Rules",
                        "messages": [
                            {
                                "role": "user",
                                "content": {
                                    "type": "text",
                                    "text": f"Audit this draft against the 82 Humanizer Rules and check for banned words, rhythm, and Flesch score:\n\n{draft}"
                                }
                            }
                        ]
                    }
                }

        # Unknown method
        if msg_id is not None:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {
                    "code": -32601,
                    "message": f"Method '{method}' not found"
                }
            }
        return None

def run_stdio_server():
    """Runs the MCP server over standard input/output."""
    # Ensure stdout and stdin do not mangle unicode
    if hasattr(sys.stdout, 'reconfigure'):
        try:
            sys.stdout.reconfigure(encoding='utf-8')
        except Exception:
            pass
    if hasattr(sys.stdin, 'reconfigure'):
        try:
            sys.stdin.reconfigure(encoding='utf-8')
        except Exception:
            pass

    server = LinkedInNexusMCPServer()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            res = server.handle_request(req)
            if res is not None:
                sys.stdout.write(json.dumps(res, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        except Exception as e:
            err_res = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {str(e)}"}
            }
            sys.stdout.write(json.dumps(err_res) + "\n")
            sys.stdout.flush()

if __name__ == "__main__":
    run_stdio_server()
