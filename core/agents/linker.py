"""Universal Outbound Agent Registry & Bridge (MCP HTTP, MCP Stdio, A2A, Webhook/REST)."""
import hashlib
import json
import os
import subprocess
import uuid
from typing import Any, Dict, List, Optional
import requests

from core.db.database import get_connection, write_transaction
from core.guardrails.safety import SafetyGuardrails
from core.security.quarantine import sanitize_untrusted_text
from core.security.url_guard import validate_external_url

SUPPORTED_PROTOCOLS = {"mcp_http", "mcp_stdio", "a2a", "webhook_rest"}

AGENT_LINK_PRESETS: List[Dict[str, Any]] = [
    {
        "agent_id": "github-seo-agent",
        "name": "GitHub SEO Agent",
        "protocol": "mcp_http",
        "endpoint": "http://127.0.0.1:8500/mcp",
        "allow_localhost": True,
        "auth_header": "",
        "auth_env_var": "",
        "description": "Standalone GitHub SEO & GEO Discoverability Engine (MCP + A2A).",
    },
    {
        "agent_id": "n8n-workflow",
        "name": "n8n Workflow Agent",
        "protocol": "webhook_rest",
        "endpoint": "http://127.0.0.1:5678/webhook/linkedin-agent",
        "allow_localhost": True,
        "auth_header": "Authorization",
        "auth_env_var": "N8N_API_KEY",
        "description": "Trigger any n8n workflow automation from LinkedIn Nexus.",
    },
    {
        "agent_id": "dify-agent",
        "name": "Dify Workflow / Agent",
        "protocol": "webhook_rest",
        "endpoint": "https://api.dify.ai/v1/workflows/run",
        "allow_localhost": False,
        "auth_header": "Authorization",
        "auth_env_var": "DIFY_API_KEY",
        "description": "Run Dify agentic workflows via REST API.",
    },
    {
        "agent_id": "flowise-agent",
        "name": "Flowise Agent",
        "protocol": "webhook_rest",
        "endpoint": "http://127.0.0.1:3000/api/v1/prediction/default",
        "allow_localhost": True,
        "auth_header": "Authorization",
        "auth_env_var": "FLOWISE_API_KEY",
        "description": "Visual LLM flow orchestration endpoint.",
    },
    {
        "agent_id": "langflow-agent",
        "name": "LangFlow Agent",
        "protocol": "webhook_rest",
        "endpoint": "http://127.0.0.1:7860/api/v1/run/default",
        "allow_localhost": True,
        "auth_header": "x-api-key",
        "auth_env_var": "LANGFLOW_API_KEY",
        "description": "LangFlow visual agent pipeline runtime.",
    },
    {
        "agent_id": "openclaw-agent",
        "name": "OpenClaw Personal AI Assistant",
        "protocol": "a2a",
        "endpoint": "http://127.0.0.1:18789/a2a",
        "allow_localhost": True,
        "auth_header": "Authorization",
        "auth_env_var": "OPENCLAW_GATEWAY_TOKEN",
        "description": "Delegate multi-channel tasks to OpenClaw via A2A.",
    },
    {
        "agent_id": "paperclip-orchestrator",
        "name": "Paperclip Company Orchestrator",
        "protocol": "webhook_rest",
        "endpoint": "http://127.0.0.1:3100/api/tasks",
        "allow_localhost": True,
        "auth_header": "Authorization",
        "auth_env_var": "PAPERCLIP_API_KEY",
        "description": "Report status or delegate multi-agent org tasks to Paperclip.",
    },
    {
        "agent_id": "playwright-mcp",
        "name": "Microsoft Playwright MCP",
        "protocol": "mcp_stdio",
        "endpoint": '["npx", "-y", "@playwright/mcp@latest"]',
        "allow_localhost": True,
        "auth_header": "",
        "auth_env_var": "",
        "description": "Browser automation MCP server via stdio.",
    },
    {
        "agent_id": "github-mcp-official",
        "name": "Official GitHub MCP Server",
        "protocol": "mcp_http",
        "endpoint": "https://api.githubcopilot.com/mcp/",
        "allow_localhost": False,
        "auth_header": "Authorization",
        "auth_env_var": "GITHUB_TOKEN",
        "description": "GitHub repository, issue, and PR MCP server.",
    },
]


def _canonical_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _looks_like_plaintext_secret(val: str) -> bool:
    v = (val or "").strip()
    if not v:
        return False
    return v.startswith(("sk-", "ghp_", "gho_", "AIza", "xai-", "Bearer ")) or len(v) > 64


class ExternalAgentRegistry:
    """Persistent SQLite WAL registry for external agents across MCP HTTP/Stdio, A2A, and REST/Webhooks."""

    @staticmethod
    def _row_to_dict(row: Any) -> Dict[str, Any]:
        d = dict(row)
        try:
            d["capabilities"] = json.loads(d.pop("capabilities_json") or "[]")
        except Exception:
            d["capabilities"] = []
        d["allow_localhost"] = bool(d.get("allow_localhost"))
        d["enabled"] = bool(d.get("enabled", 1))
        return d

    def list_agents(self, enabled_only: bool = False) -> List[Dict[str, Any]]:
        conn = get_connection()
        c = conn.cursor()
        if enabled_only:
            c.execute("SELECT * FROM linked_agents WHERE enabled = 1 ORDER BY created_at ASC")
        else:
            c.execute("SELECT * FROM linked_agents ORDER BY created_at ASC")
        rows = c.fetchall()
        conn.close()
        return [self._row_to_dict(r) for r in rows]

    def get_agent(self, agent_id: str) -> Optional[Dict[str, Any]]:
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM linked_agents WHERE agent_id = ? LIMIT 1", (agent_id,))
        row = c.fetchone()
        conn.close()
        return self._row_to_dict(row) if row else None

    def register_agent(
        self,
        agent_id: str,
        name: str,
        protocol: str,
        endpoint: str,
        auth_header: str = "",
        auth_env_var: str = "",
        allow_localhost: bool = False,
        description: str = "",
        enabled: bool = True,
    ) -> Dict[str, Any]:
        clean_id = (agent_id or "").strip().lower().replace(" ", "-")
        if not clean_id:
            raise ValueError("agent_id is required.")
        clean_proto = (protocol or "").strip().lower()
        if clean_proto not in SUPPORTED_PROTOCOLS:
            raise ValueError(f"Unsupported protocol '{clean_proto}'. Must be one of {sorted(SUPPORTED_PROTOCOLS)}.")

        clean_endpoint = (endpoint or "").strip()
        if not clean_endpoint:
            raise ValueError("endpoint is required.")

        if clean_proto in {"mcp_http", "a2a", "webhook_rest"}:
            ok, reason = validate_external_url(clean_endpoint, allow_linkedin=True, allow_localhost=allow_localhost)
            if not ok:
                raise ValueError(f"Blocked endpoint URL for '{clean_id}': {reason}")
        elif clean_proto == "mcp_stdio":
            try:
                argv = json.loads(clean_endpoint)
                if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
                    raise ValueError("mcp_stdio endpoint must be a JSON array of command strings.")
            except json.JSONDecodeError as exc:
                raise ValueError(f"mcp_stdio endpoint must be valid JSON argv array: {exc}")

        if _looks_like_plaintext_secret(auth_env_var):
            raise ValueError("auth_env_var must be an environment variable name (e.g. N8N_API_KEY), never a plaintext secret.")

        with write_transaction() as (_, cursor):
            cursor.execute(
                """
                INSERT INTO linked_agents
                (agent_id, name, protocol, endpoint, auth_header, auth_env_var, allow_localhost, description, enabled, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(agent_id) DO UPDATE SET
                    name = excluded.name,
                    protocol = excluded.protocol,
                    endpoint = excluded.endpoint,
                    auth_header = excluded.auth_header,
                    auth_env_var = excluded.auth_env_var,
                    allow_localhost = excluded.allow_localhost,
                    description = excluded.description,
                    enabled = excluded.enabled,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    clean_id,
                    (name or clean_id).strip(),
                    clean_proto,
                    clean_endpoint,
                    (auth_header or "").strip(),
                    (auth_env_var or "").strip(),
                    1 if allow_localhost else 0,
                    (description or "").strip(),
                    1 if enabled else 0,
                ),
            )
        return self.get_agent(clean_id) or {"agent_id": clean_id}

    def update_discovery(self, agent_id: str, capabilities: List[Dict[str, Any]], manifest_hash: str) -> None:
        with write_transaction() as (_, cursor):
            cursor.execute(
                """
                UPDATE linked_agents
                SET capabilities_json = ?, pinned_manifest_hash = ?, updated_at = CURRENT_TIMESTAMP
                WHERE agent_id = ?
                """,
                (json.dumps(capabilities, ensure_ascii=False), manifest_hash, agent_id),
            )

    def delete_agent(self, agent_id: str) -> bool:
        with write_transaction() as (_, cursor):
            cursor.execute("DELETE FROM linked_agents WHERE agent_id = ?", (agent_id,))
            return cursor.rowcount > 0


class UniversalAgentBridge:
    """Executes discovery and quarantined invocations against any linked external agent."""

    def __init__(
        self,
        registry: Optional[ExternalAgentRegistry] = None,
        guardrails: Optional[SafetyGuardrails] = None,
    ):
        self.registry = registry or ExternalAgentRegistry()
        self.guardrails = guardrails or SafetyGuardrails()

    @staticmethod
    def _resolve_headers(agent: Dict[str, Any]) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "traceparent": SafetyGuardrails.generate_traceparent(),
        }
        header_name = (agent.get("auth_header") or "").strip()
        env_var = (agent.get("auth_env_var") or "").strip()
        if header_name and env_var:
            secret = os.getenv(env_var, "")
            if not secret:
                try:
                    conn = get_connection()
                    c = conn.cursor()
                    c.execute("SELECT value FROM settings WHERE key = ? LIMIT 1", (env_var,))
                    row = c.fetchone()
                    conn.close()
                    if row and row[0]:
                        secret = row[0]
                except Exception:
                    pass
            if secret:
                if header_name.lower() == "authorization" and not secret.lower().startswith("bearer "):
                    headers[header_name] = f"Bearer {secret}"
                else:
                    headers[header_name] = secret
        return headers

    @staticmethod
    def _log_audit(agent_id: str, action: str, status: str, payload: Any, traceparent: str, details: str) -> None:
        try:
            sha = SafetyGuardrails.compute_payload_sha256(
                payload if isinstance(payload, dict) else {"value": str(payload)}
            )
            with write_transaction() as (_, cursor):
                cursor.execute(
                    """
                    INSERT INTO audit_ledger
                    (intent_id, action_type, autonomy_tier, status, payload_sha256, traceparent, details)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"ext-{uuid.uuid4().hex[:10]}",
                        f"external_agent:{agent_id}:{action}",
                        2,
                        status,
                        sha,
                        traceparent,
                        details[:400],
                    ),
                )
        except Exception:
            pass

    @staticmethod
    def _derive_agent_card_url(endpoint: str) -> str:
        clean = endpoint.rstrip("/")
        if clean.endswith("/.well-known/agent.json"):
            return clean
        if clean.endswith("/a2a"):
            clean = clean[:-4]
        return f"{clean}/.well-known/agent.json"

    @staticmethod
    def _run_stdio_jsonrpc(argv: List[str], requests_list: List[Dict[str, Any]], timeout: int = 15) -> List[Dict[str, Any]]:
        stdin_blob = "\n".join(json.dumps(r, ensure_ascii=False) for r in requests_list) + "\n"
        proc = subprocess.run(
            argv,
            input=stdin_blob,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
        )
        responses: List[Dict[str, Any]] = []
        for line in (proc.stdout or "").splitlines():
            s = line.strip()
            if not s or not s.startswith("{"):
                continue
            try:
                responses.append(json.loads(s))
            except Exception:
                continue
        return responses

    def discover(self, agent_id: str, timeout: int = 12) -> Dict[str, Any]:
        agent = self.registry.get_agent(agent_id)
        if not agent:
            return {"status": "not_found", "message": f"Linked agent '{agent_id}' not found."}

        proto = agent["protocol"]
        endpoint = agent["endpoint"]
        headers = self._resolve_headers(agent)

        if proto == "mcp_http":
            ok, reason = validate_external_url(endpoint, allow_localhost=agent["allow_localhost"])
            if not ok:
                return {"status": "blocked_ssrf", "message": reason}
            rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
            res = requests.post(endpoint, headers=headers, json=rpc, timeout=timeout)
            res.raise_for_status()
            data = res.json()
            tools = data.get("result", {}).get("tools", [])
            digest = _canonical_sha256(tools)
            prev_hash = agent.get("pinned_manifest_hash") or ""
            manifest_changed = bool(prev_hash and prev_hash != digest)
            self.registry.update_discovery(agent_id, tools, digest)
            return {
                "status": "discovered",
                "agent_id": agent_id,
                "protocol": proto,
                "capabilities": tools,
                "manifest_sha256": digest,
                "manifest_changed": manifest_changed,
            }

        if proto == "mcp_stdio":
            argv = json.loads(endpoint)
            resps = self._run_stdio_jsonrpc(
                argv,
                [
                    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                ],
                timeout=timeout,
            )
            tools = []
            for r in resps:
                if r.get("id") == 2 and isinstance(r.get("result"), dict):
                    tools = r["result"].get("tools", [])
                    break
            digest = _canonical_sha256(tools)
            self.registry.update_discovery(agent_id, tools, digest)
            return {
                "status": "discovered",
                "agent_id": agent_id,
                "protocol": proto,
                "capabilities": tools,
                "manifest_sha256": digest,
            }

        if proto == "a2a":
            card_url = self._derive_agent_card_url(endpoint)
            ok, reason = validate_external_url(card_url, allow_localhost=agent["allow_localhost"])
            if not ok:
                return {"status": "blocked_ssrf", "message": reason}
            res = requests.get(card_url, headers=headers, timeout=timeout)
            res.raise_for_status()
            card = res.json()
            skills = card.get("skills", [])
            digest = _canonical_sha256(skills)
            self.registry.update_discovery(agent_id, skills, digest)
            return {
                "status": "discovered",
                "agent_id": agent_id,
                "protocol": proto,
                "agent_card": card,
                "capabilities": skills,
                "manifest_sha256": digest,
            }

        return {
            "status": "configured",
            "agent_id": agent_id,
            "protocol": proto,
            "capabilities": agent.get("capabilities", []),
            "message": "Webhook/REST agent does not require schema discovery.",
        }

    def invoke(
        self,
        agent_id: str,
        tool_or_skill: str,
        arguments: Optional[Dict[str, Any]] = None,
        method: str = "POST",
        timeout: int = 20,
    ) -> Dict[str, Any]:
        if self.guardrails.is_circuit_open():
            return {"status": "blocked_circuit_open", "message": "Circuit breaker is OPEN."}

        agent = self.registry.get_agent(agent_id)
        if not agent:
            return {"status": "not_found", "message": f"Linked agent '{agent_id}' not found."}
        if not agent.get("enabled", True):
            return {"status": "disabled", "message": f"Linked agent '{agent_id}' is disabled."}

        proto = agent["protocol"]
        endpoint = agent["endpoint"]
        args = arguments or {}
        headers = self._resolve_headers(agent)
        traceparent = headers["traceparent"]

        raw_text = ""
        raw_payload: Any = {}

        if proto == "mcp_http":
            ok, reason = validate_external_url(endpoint, allow_localhost=agent["allow_localhost"])
            if not ok:
                return {"status": "blocked_ssrf", "message": reason}
            rpc = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": tool_or_skill, "arguments": args},
            }
            res = requests.post(endpoint, headers=headers, json=rpc, timeout=timeout)
            res.raise_for_status()
            raw_payload = res.json()
            content_list = raw_payload.get("result", {}).get("content", [])
            if isinstance(content_list, list) and content_list:
                raw_text = "\n".join(str(c.get("text", "")) for c in content_list if isinstance(c, dict))
            else:
                raw_text = json.dumps(raw_payload, ensure_ascii=False)

        elif proto == "mcp_stdio":
            argv = json.loads(endpoint)
            resps = self._run_stdio_jsonrpc(
                argv,
                [
                    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": tool_or_skill, "arguments": args},
                    },
                ],
                timeout=timeout,
            )
            call_resp = next((r for r in resps if r.get("id") == 2), {})
            raw_payload = call_resp
            content_list = call_resp.get("result", {}).get("content", []) if isinstance(call_resp, dict) else []
            raw_text = "\n".join(str(c.get("text", "")) for c in content_list if isinstance(c, dict)) or json.dumps(call_resp)

        elif proto == "a2a":
            ok, reason = validate_external_url(endpoint, allow_localhost=agent["allow_localhost"])
            if not ok:
                return {"status": "blocked_ssrf", "message": reason}
            task_rpc = {
                "jsonrpc": "2.0",
                "id": f"task-{uuid.uuid4().hex[:8]}",
                "method": "tasks/send",
                "params": {
                    "skill": tool_or_skill,
                    "arguments": args,
                },
            }
            res = requests.post(endpoint, headers=headers, json=task_rpc, timeout=timeout)
            res.raise_for_status()
            raw_payload = res.json()
            result_obj = raw_payload.get("result", {})
            raw_text = (
                result_obj.get("output")
                or result_obj.get("message")
                or json.dumps(raw_payload, ensure_ascii=False)
            )

        elif proto == "webhook_rest":
            ok, reason = validate_external_url(endpoint, allow_localhost=agent["allow_localhost"])
            if not ok:
                return {"status": "blocked_ssrf", "message": reason}
            body = {"action": tool_or_skill, **args}
            if method.upper() == "GET":
                res = requests.get(endpoint, headers=headers, params=body, timeout=timeout)
            else:
                res = requests.post(endpoint, headers=headers, json=body, timeout=timeout)
            res.raise_for_status()
            raw_text = res.text
            try:
                raw_payload = res.json()
            except Exception:
                raw_payload = {"text": raw_text}

        quarantined = sanitize_untrusted_text(raw_text, max_len=12000)
        self._log_audit(
            agent_id,
            tool_or_skill,
            "DISPATCHED",
            {"tool": tool_or_skill, "arguments": args},
            traceparent,
            f"protocol={proto}; injection_detected={quarantined['injection_detected']}",
        )
        return {
            "status": "success",
            "agent_id": agent_id,
            "protocol": proto,
            "tool": tool_or_skill,
            "traceparent": traceparent,
            "tainted": True,
            "injection_detected": quarantined["injection_detected"],
            "injection_flags": quarantined["matches"],
            "sanitized_output": quarantined["clean_text"],
            "wrapped_output": quarantined["wrapped_text"],
            "raw": raw_payload,
        }
