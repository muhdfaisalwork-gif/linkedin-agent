"""
GitHub SEO Agent — MCP Server (Model Context Protocol 2024-11-05)
Exposes audit, launch pack, and community file generation as JSON-RPC 2.0 tools
for Claude Desktop, Cursor, and other MCP-compatible hosts.
"""
import sys
import json
import os
import hashlib
from typing import Dict, Any, Optional, List
from core.seo_engine import GitHubSEOAgent


class GitHubSEOMCPServer:
    """Lightweight MCP (Model Context Protocol) stdio server for GitHub SEO Agent."""

    def __init__(self, repo_dir: Optional[str] = None):
        self.protocol_version = "2024-11-05"
        self.repo_dir = repo_dir or os.getcwd()
        owner = os.getenv("REPO_OWNER", "owner")
        name = os.getenv("REPO_NAME", "repo")
        self.agent = GitHubSEOAgent(owner, name, repo_dir=self.repo_dir)

    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Returns JSON-Schema tool definitions for MCP tools/list."""
        return [
            {
                "name": "audit_repo_seo",
                "description": "Audits a GitHub repository directory for SEO health, keyword density, badges, CI, and community standards. Returns a 0-100 score.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "repo_dir": {
                            "type": "string",
                            "description": "Path to repository root directory to audit."
                        }
                    }
                }
            },
            {
                "name": "generate_launch_pack",
                "description": "Generates multi-channel launch copy for Hacker News, Reddit, Twitter/X, Product Hunt, and GitHub Releases.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "channel": {
                            "type": "string",
                            "enum": ["all", "hacker_news", "reddit", "twitter_thread", "product_hunt", "release_notes"],
                            "description": "Target channel for launch copy.",
                            "default": "all"
                        },
                        "use_ai": {
                            "type": "boolean",
                            "description": "Use OpenRouter free models + AntiSlopLinter for AI synthesis.",
                            "default": False
                        },
                        "angle": {
                            "type": "string",
                            "description": "Custom strategic angle or hook."
                        },
                        "model": {
                            "type": "string",
                            "description": "OpenRouter free model ID."
                        }
                    }
                }
            },
            {
                "name": "generate_community_files",
                "description": "Generates GitHub Community Standards file contents (CI workflow, issue templates, CONTRIBUTING, SECURITY, CODE_OF_CONDUCT).",
                "inputSchema": {
                    "type": "object",
                    "properties": {}
                }
            },
            {
                "name": "generate_readme",
                "description": "Generates a search-optimized, high-converting README template with Shields.io badges, features, comparison table, and tech stack.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "project_name": {
                            "type": "string",
                            "description": "Project title"
                        },
                        "tagline": {
                            "type": "string",
                            "description": "One-sentence project hook/tagline",
                            "default": "An awesome open-source project"
                        },
                        "features": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of core features"
                        },
                        "tech_stack": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Technologies and libraries used"
                        }
                    },
                    "required": ["project_name"]
                }
            }
        ]

    def get_tool_manifest_hash(self) -> str:
        """Computes a canonical SHA-256 hash of tool definitions for MCPTox schema-pinning defense."""
        canonical = json.dumps(self.get_tool_definitions(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def verify_tool_manifest(self, expected_hash: Optional[str] = None) -> Dict[str, Any]:
        current = self.get_tool_manifest_hash()
        pinned = expected_hash or os.getenv("MCP_MANIFEST_SHA256") or current
        return {"verified": current == pinned, "current_hash": current, "expected_hash": pinned}

    def execute_tool(self, name: str, arguments: Dict[str, Any]) -> str:
        """Dispatches tool execution and returns result as text."""
        if name == "audit_repo_seo":
            repo_dir = arguments.get("repo_dir", self.repo_dir)
            resolved_dir = os.path.realpath(repo_dir)
            if not os.path.isdir(resolved_dir):
                raise ValueError(f"Repository directory does not exist: {repo_dir}")
            agent = GitHubSEOAgent(self.agent.repo_owner, self.agent.repo_name, repo_dir=resolved_dir)
            audit = agent.audit_repository()
            lines = [
                f"### GitHub SEO Audit Score: {audit['score']}/100 (Grade: {audit['grade']})\n",
                "**Checklist**:"
            ]
            for item in audit["checklist"]:
                lines.append(f"- ✓ {item}")
            lines.append(f"\n**Recommended Topics**: {', '.join(audit['recommended_topics'])}")
            lines.append(f"\n**CLI Command**: `{agent.get_gh_cli_topics_command()}`")
            return "\n".join(lines)

        elif name == "generate_launch_pack":
            channel = arguments.get("channel", "all")
            use_ai = bool(arguments.get("use_ai", False))
            if use_ai:
                from core.ai_synthesizer import AISynthesizer
                synth = AISynthesizer(model=arguments.get("model") or "google/gemma-4-31b-it:free")
                info = self.agent.introspect_repository()
                repo_url = f"https://github.com/{self.agent.repo_owner}/{self.agent.repo_name}"
                res = synth.synthesize_launch_copy(
                    repo_url,
                    info["project_name"],
                    info.get("features") or ["open-source"],
                    channel if channel != "all" else "hacker_news",
                    arguments.get("angle", ""),
                )
                if "result" in res and res["result"]:
                    return f"### AI Launch Pack ({channel}, model={res.get('model_used')}):\n\n{res['result']}"
            packs = self.agent.generate_launch_pack(channel=channel)
            lines = [f"### Launch Pack ({channel}):\n"]
            for ch, text in packs.items():
                lines.append(f"#### {ch.upper()}\n{text}\n---\n")
            return "\n".join(lines)

        elif name == "generate_community_files":
            files = self.agent.generate_community_health_files()
            lines = ["### Community Health Files:\n"]
            for path in files:
                lines.append(f"- {path}")
            return "\n".join(lines)

        elif name == "generate_readme":
            project_name = arguments.get("project_name", self.agent.repo_name)
            tagline = arguments.get("tagline", "An awesome open-source project")
            features = arguments.get("features") or ["High Performance", "Open Source"]
            tech_stack = arguments.get("tech_stack") or ["Python"]
            readme_text = self.agent.generate_optimized_readme(project_name, tagline, features, tech_stack)
            return readme_text

        raise ValueError(f"Unknown tool: {name}")

    def handle_request(self, req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Handles a single JSON-RPC 2.0 request."""
        method = req.get("method")
        msg_id = req.get("id")

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": self.protocol_version,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "github-seo-agent", "version": "1.0.0"}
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
                "result": {"tools": self.get_tool_definitions()}
            }

        elif method == "tools/call":
            params = req.get("params", {})
            name = params.get("name")
            arguments = params.get("arguments") or {}
            try:
                result_text = self.execute_tool(name, arguments)
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {"content": [{"type": "text", "text": result_text}]}
                }
            except Exception as e:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "isError": True,
                        "content": [{"type": "text", "text": f"Error: {str(e)}"}]
                    }
                }

        if msg_id is not None:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Method '{method}' not found"}
            }
        return None

    def run_stdio(self):
        """Runs the MCP server over stdin/stdout line-by-line."""
        if hasattr(sys.stdout, "reconfigure"):
            try:
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
        if hasattr(sys.stdin, "reconfigure"):
            try:
                sys.stdin.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
                resp = self.handle_request(req)
                if resp is not None:
                    sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                    sys.stdout.flush()
            except json.JSONDecodeError:
                continue


if __name__ == "__main__":
    server = GitHubSEOMCPServer()
    server.run_stdio()
