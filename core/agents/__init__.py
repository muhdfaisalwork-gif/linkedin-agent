"""External Agent Linker & Bridge package (MCP HTTP/Stdio, A2A, Webhook/REST)."""
from .linker import AGENT_LINK_PRESETS, ExternalAgentRegistry, UniversalAgentBridge

__all__ = [
    "AGENT_LINK_PRESETS",
    "ExternalAgentRegistry",
    "UniversalAgentBridge",
]
