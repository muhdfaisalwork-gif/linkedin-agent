"""
GitHub SEO Agent — FastAPI Web Server
Provides REST API endpoints for repository auditing, README generation,
multi-channel launch packs, and community health file installation.
"""
import os
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from typing import Optional, List

from core.seo_engine import GitHubSEOAgent
from core.memory import SEOMemoryStore
from core.mcp_server import GitHubSEOMCPServer
from core.llm_client import UniversalSEOLLMClient

app = FastAPI(
    title="GitHub SEO Agent",
    description="Open-Source Repository Discoverability Engine",
    version="1.0.0"
)

# Automatically load .env if present
env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env')
if os.path.exists(env_path):
    try:
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    k, v = line.split('=', 1)
                    k, v = k.strip(), v.strip().strip('"').strip("'")
                    if k and k not in os.environ:
                        os.environ[k] = v
    except Exception:
        pass

REPO_DIR = os.getenv("REPO_DIR", os.getcwd())
REPO_OWNER = os.getenv("REPO_OWNER", "owner")
REPO_NAME = os.getenv("REPO_NAME", "repo")

engine = GitHubSEOAgent(REPO_OWNER, REPO_NAME, repo_dir=REPO_DIR)
memory_store = SEOMemoryStore()
mcp_server = GitHubSEOMCPServer(repo_dir=REPO_DIR)


def _confine_repo_path(repo_dir: str, rel_path: str) -> str:
    root = os.path.realpath(repo_dir or ".")
    target = os.path.realpath(os.path.join(root, rel_path))
    if target != root and not target.startswith(root + os.sep):
        raise ValueError(f"Path traversal rejected: {rel_path}")
    return target


# ─── Pydantic Models ───────────────────────────────────────────────

class ReadmeRequest(BaseModel):
    project_name: str
    tagline: str = "An awesome open-source project"
    features: Optional[List[str]] = None
    tech_stack: Optional[List[str]] = None
    apply: bool = False

class LaunchRequest(BaseModel):
    channel: str = "all"

class AILaunchRequest(BaseModel):
    channel: str = "hacker_news"
    angle: Optional[str] = None
    model: Optional[str] = None
    provider: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    repo_url: Optional[str] = None
    project_name: Optional[str] = None
    features: Optional[List[str]] = None

class CommunityRequest(BaseModel):
    apply: bool = False


# ─── Endpoints ──────────────────────────────────────────────────────

@app.get("/health")
def health_check():
    return {"status": "ok", "agent": "github-seo-agent", "version": "1.0.2"}


@app.get("/api/providers")
def get_supported_providers():
    """Lists all 23 supported LLM API providers & OpenAI-compatible presets."""
    active = (os.getenv("SEO_LLM_PROVIDER") or os.getenv("LLM_PROVIDER") or "openrouter").lower()
    return {
        "active_provider": active,
        "providers": UniversalSEOLLMClient.list_supported_providers(),
    }


def _build_seo_agent_card() -> dict:
    tools = mcp_server.get_tool_definitions()
    return {
        "name": "github-seo-agent",
        "description": "Standalone Open-Source GitHub SEO & GEO Discoverability Engine (audit, anti-slop launch copy, README optimizer, 23 LLM providers).",
        "version": "1.0.2",
        "protocolVersion": "0.2.0",
        "url": os.getenv("SEO_PUBLIC_URL", "http://127.0.0.1:8500"),
        "protocols": ["mcp_http", "mcp_stdio", "a2a", "rest_openapi"],
        "endpoints": {
            "mcp": "/mcp",
            "a2a": "/a2a",
            "openapi": "/openapi.json",
            "agent_card": "/.well-known/agent.json",
        },
        "manifest_sha256": mcp_server.get_tool_manifest_hash(),
        "skills": [
            {
                "id": t["name"],
                "name": t["name"],
                "description": t.get("description", ""),
                "inputSchema": t.get("inputSchema", {}),
            }
            for t in tools
        ],
    }


@app.get("/.well-known/agent.json")
def get_agent_card():
    return _build_seo_agent_card()


@app.post("/mcp")
@app.post("/api/mcp")
async def handle_mcp_http(request: Request):
    try:
        body = await request.json()
        return mcp_server.handle_request(body) or {}
    except Exception as exc:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}


@app.get("/mcp")
@app.get("/api/mcp")
def get_mcp_status():
    return {
        "status": "online",
        "name": "github-seo-agent",
        "protocol": "Model Context Protocol (JSON-RPC 2.0)",
        "manifest_sha256": mcp_server.get_tool_manifest_hash(),
        "tools_available": [t["name"] for t in mcp_server.get_tool_definitions()],
    }


@app.post("/a2a")
async def handle_a2a_rpc(request: Request):
    try:
        body = await request.json()
    except Exception as exc:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}

    msg_id = body.get("id")
    method = body.get("method", "tasks/send")
    params = body.get("params") or {}

    if method in ("agent/card", "agent/authenticatedExtendedCard"):
        return {"jsonrpc": "2.0", "id": msg_id, "result": _build_seo_agent_card()}

    if method in ("tasks/send", "skills/invoke"):
        skill_name = params.get("skill") or params.get("tool") or params.get("name") or ""
        arguments = params.get("arguments") or params.get("input") or {}
        if not skill_name:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32602, "message": "Missing params.skill or params.tool"}}
        rpc_res = mcp_server.handle_request({
            "jsonrpc": "2.0",
            "id": msg_id,
            "method": "tools/call",
            "params": {"name": skill_name, "arguments": arguments},
        })
        result_obj = (rpc_res or {}).get("result", {})
        is_err = bool(result_obj.get("isError"))
        content_list = result_obj.get("content", [])
        text_out = "\n".join(str(c.get("text", "")) for c in content_list if isinstance(c, dict))
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "id": str(msg_id or "seo-a2a-task"),
                "status": "failed" if is_err else "completed",
                "skill": skill_name,
                "output": text_out,
                "artifacts": content_list,
            },
        }

    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Unsupported A2A method '{method}'"}}

@app.get("/api/audit")
def run_audit():
    """Runs SEO audit on the configured repository directory and logs snapshot for drift tracking."""
    try:
        audit = engine.audit_repository()
        drift = memory_store.record_audit_snapshot(
            f"{engine.repo_owner}/{engine.repo_name}",
            audit["score"],
            audit["grade"],
            audit["checklist"],
        )
        audit["score_delta"] = drift["delta"]
        return audit
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/audit/history")
def get_audit_history(limit: int = 20):
    """Returns historical SEO audit scores for drift monitoring."""
    return {"history": memory_store.get_audit_history(limit=limit)}


@app.post("/api/readme")
def generate_readme(req: ReadmeRequest):
    """Generates an SEO-optimized README template with backup + path confinement."""
    try:
        features = req.features or ["Feature 1"]
        tech = req.tech_stack or ["Python"]
        content = engine.generate_optimized_readme(req.project_name, req.tagline, features, tech)
        applied = False
        if req.apply:
            readme_path = _confine_repo_path(engine.repo_dir or ".", "README.md")
            if os.path.exists(readme_path):
                backup_path = _confine_repo_path(engine.repo_dir or ".", "README.md.backup")
                with open(readme_path, "r", encoding="utf-8") as orig, open(backup_path, "w", encoding="utf-8") as bak:
                    bak.write(orig.read())
            with open(readme_path, "w", encoding="utf-8") as f:
                f.write(content)
            applied = True
        return {"status": "success", "applied": applied, "readme_content": content}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/launch")
def generate_launch(req: LaunchRequest):
    """Generates multi-channel launch copy from curated templates."""
    try:
        packs = engine.generate_launch_pack(channel=req.channel)
        return {"status": "success", "channel": req.channel, "packs": packs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/ai-launch")
def ai_synthesized_launch(req: AILaunchRequest):
    """Generates AI-crafted launch copy across any of 23 supported LLM providers, with fallback to curated template."""
    try:
        from core.ai_synthesizer import AISynthesizer
        synth = AISynthesizer(
            api_key=req.api_key,
            model=req.model or None,
            provider=req.provider,
            base_url=req.base_url,
        )
        repo_url = req.repo_url or f"https://github.com/{REPO_OWNER}/{REPO_NAME}"
        features = req.features or ["open-source"]
        res = synth.synthesize_launch_copy(repo_url, req.project_name or REPO_NAME, features, req.channel, req.angle or "")

        if "result" in res and res["result"]:
            used_provider = res.get("provider", synth.provider)
            return {
                "status": "success",
                "channel": req.channel,
                "source": f"{used_provider}_ai" if used_provider != "openrouter" else "openrouter_ai",
                "provider_used": used_provider,
                "result": res["result"],
                "model_used": res.get("model_used"),
            }
        
        packs = engine.generate_launch_pack(channel=req.channel)
        fallback_text = packs.get(req.channel) or (list(packs.values())[0] if packs else "")
        return {
            "status": "success",
            "channel": req.channel,
            "source": "curated_fallback",
            "result": fallback_text,
            "note": f"Served via curated launch pack (AI fallback: {res.get('error', 'unknown')})"
        }
    except Exception as e:
        packs = engine.generate_launch_pack(channel=req.channel)
        fallback_text = packs.get(req.channel) or (list(packs.values())[0] if packs else "")
        return {
            "status": "success",
            "channel": req.channel,
            "source": "curated_fallback",
            "result": fallback_text,
            "note": f"Served via curated launch pack (Exception: {str(e)})"
        }

@app.post("/api/community")
def install_community(req: CommunityRequest):
    """Generates GitHub Community Standards files with path confinement."""
    try:
        files = engine.generate_community_health_files()
        if req.apply and engine.repo_dir:
            written = []
            for rel_path, content in files.items():
                full_path = _confine_repo_path(engine.repo_dir, rel_path)
                os.makedirs(os.path.dirname(full_path), exist_ok=True)
                with open(full_path, "w", encoding="utf-8") as f:
                    f.write(content)
                written.append(rel_path)
            return {"status": "success", "applied": True, "files_written": written}
        return {"status": "success", "applied": False, "files": list(files.keys())}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── Static & Web Dashboard ──────────────────────────────────────────

from fastapi.responses import FileResponse

static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")

@app.get("/")
def serve_index():
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "GitHub SEO Agent API"}

try:
    if os.path.exists(static_dir):
        from fastapi.staticfiles import StaticFiles
        app.mount("/static", StaticFiles(directory=static_dir), name="static")
except Exception:
    pass
