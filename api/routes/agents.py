"""FastAPI Routes for Universal External Agent Linker (MCP / A2A / Webhooks)."""
from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.agents.linker import AGENT_LINK_PRESETS, ExternalAgentRegistry, UniversalAgentBridge

router = APIRouter(prefix="/api/agents", tags=["external-agents"])

registry = ExternalAgentRegistry()
bridge = UniversalAgentBridge(registry=registry)


class AgentRegisterRequest(BaseModel):
    agent_id: str
    name: str
    protocol: str  # mcp_http | mcp_stdio | a2a | webhook_rest
    endpoint: str
    auth_header: str = ""
    auth_env_var: str = ""
    allow_localhost: bool = False
    description: str = ""
    enabled: bool = True


class AgentInvokeRequest(BaseModel):
    tool: str
    arguments: Optional[Dict[str, Any]] = None
    method: str = "POST"


@router.get("")
def list_linked_agents():
    return {"agents": registry.list_agents()}


@router.get("/presets")
def list_agent_presets():
    return {"presets": AGENT_LINK_PRESETS}


@router.post("/register")
def register_external_agent(req: AgentRegisterRequest):
    try:
        agent = registry.register_agent(
            agent_id=req.agent_id,
            name=req.name,
            protocol=req.protocol,
            endpoint=req.endpoint,
            auth_header=req.auth_header,
            auth_env_var=req.auth_env_var,
            allow_localhost=req.allow_localhost,
            description=req.description,
            enabled=req.enabled,
        )
        return {"status": "registered", "agent": agent}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{agent_id}/discover")
def discover_external_agent(agent_id: str):
    try:
        res = bridge.discover(agent_id)
        if res.get("status") == "not_found":
            raise HTTPException(status_code=404, detail=res.get("message"))
        if res.get("status") == "blocked_ssrf":
            raise HTTPException(status_code=400, detail=res.get("message"))
        return res
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Discovery failed: {str(exc)}")


@router.post("/{agent_id}/invoke")
def invoke_external_agent(agent_id: str, req: AgentInvokeRequest):
    try:
        res = bridge.invoke(
            agent_id=agent_id,
            tool_or_skill=req.tool,
            arguments=req.arguments or {},
            method=req.method,
        )
        if res.get("status") == "not_found":
            raise HTTPException(status_code=404, detail=res.get("message"))
        if res.get("status") in {"blocked_ssrf", "blocked_circuit_open", "disabled"}:
            raise HTTPException(status_code=400, detail=res.get("message"))
        return res
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Invocation failed: {str(exc)}")


@router.delete("/{agent_id}")
def delete_linked_agent(agent_id: str):
    removed = registry.delete_agent(agent_id)
    if not removed:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found.")
    return {"status": "deleted", "agent_id": agent_id}
