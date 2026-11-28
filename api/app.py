import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response

from core.db.database import init_db
from core.scheduler.agent_runner import AutonomousAgentRunner
from core.mcp.server import LinkedInNexusMCPServer

from api.routes import posts, profile, brain, comments, inbox, analytics, settings, planner, reach, seo, hitl, career, agents

runner = AutonomousAgentRunner(check_interval_seconds=60)
mcp_server = LinkedInNexusMCPServer()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: initialize database and load persisted settings
    init_db()
    try:
        from core.db.database import get_connection
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT key, value FROM settings")
        for k, v in c.fetchall():
            if v and not os.getenv(k):
                os.environ[k] = v
        conn.close()
    except Exception:
        pass
    runner.start()
    yield
    # Shutdown: stop scheduler
    runner.stop()

app = FastAPI(
    title="LinkedIn Nexus Agent - Autonomous Studio",
    description="Open-Source Autonomous LinkedIn Agent with Evolving Brain and 82-Rule Writing Engine",
    version="1.0.0",
    lifespan=lifespan
)

# CORS setup — confine to explicit local origins by default
_cors_origins = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:8000,http://127.0.0.1:8000,http://localhost:8500,http://127.0.0.1:8500",
    ).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API Routers
app.include_router(posts.router)
app.include_router(profile.router)
app.include_router(brain.router)
app.include_router(comments.router)
app.include_router(inbox.router)
app.include_router(analytics.router)
app.include_router(settings.router)
app.include_router(planner.router)
app.include_router(reach.router)
app.include_router(seo.router)
app.include_router(hitl.router)
app.include_router(career.router)
app.include_router(agents.router)

# A2A (Agent-to-Agent) Discovery Card & Task Dispatch
def _build_a2a_agent_card() -> dict:
    tools = mcp_server.get_tool_definitions()
    return {
        "name": "linkedin-nexus-agent",
        "description": "Autonomous LinkedIn Nexus Studio: 82-rule writing engine, Dual-LLM quarantine, HITL queue, CV tailoring, 23 LLM providers, and universal external agent linker.",
        "version": "1.0.3",
        "protocolVersion": "0.2.0",
        "url": os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000"),
        "protocols": ["mcp_http", "mcp_stdio", "a2a", "rest_openapi"],
        "endpoints": {
            "mcp": "/mcp",
            "a2a": "/a2a",
            "openapi": "/openapi.json",
            "agent_card": "/.well-known/agent.json",
        },
        "capabilities": {
            "streaming": False,
            "pushNotifications": False,
            "hitlSafetyGate": True,
            "dualLlmQuarantine": True,
            "llmProviders": 23,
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
def get_a2a_agent_card():
    return _build_a2a_agent_card()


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
        return {"jsonrpc": "2.0", "id": msg_id, "result": _build_a2a_agent_card()}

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
                "id": str(msg_id or "a2a-task"),
                "status": "failed" if is_err else "completed",
                "skill": skill_name,
                "output": text_out,
                "artifacts": content_list,
            },
        }

    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Unsupported A2A method '{method}'"}}

# Model Context Protocol (MCP) HTTP Endpoint
@app.post("/mcp")
@app.post("/api/mcp")
async def handle_mcp_http(request: Request):
    try:
        body = await request.json()
        res = mcp_server.handle_request(body)
        return res or {}
    except Exception as e:
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32700, "message": f"Parse error: {str(e)}"}
        }

@app.get("/mcp")
@app.get("/api/mcp")
def get_mcp_status():
    return {
        "status": "online",
        "name": "linkedin-nexus-agent",
        "protocol": "Model Context Protocol (JSON-RPC 2.0)",
        "tools_available": [t["name"] for t in mcp_server.get_tool_definitions()]
    }

# Mount static and storage folders
BASE_DIR = os.path.dirname(os.path.dirname(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
STORAGE_IMAGES_DIR = os.path.join(BASE_DIR, "storage", "images")

os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(STORAGE_IMAGES_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/storage/images", StaticFiles(directory=STORAGE_IMAGES_DIR), name="storage_images")

@app.get("/")
def serve_dashboard():
    index_file = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return {"message": "LinkedIn Nexus Agent Studio API running. Open /static/index.html"}

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)

