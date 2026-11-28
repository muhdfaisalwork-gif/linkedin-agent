#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Automated MCP Installer for GitHub SEO Agent (Claude Desktop, Cursor, Windsurf, Antigravity)."""

import os
import sys
import json
import shutil
from pathlib import Path
from typing import Optional

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def get_claude_desktop_config_path() -> Optional[Path]:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "Claude" / "claude_desktop_config.json"
    elif sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    else:
        return Path.home() / ".config" / "Claude" / "claude_desktop_config.json"
    return None


def install_for_claude_desktop():
    config_path = get_claude_desktop_config_path()
    project_root = Path(__file__).resolve().parent.parent
    run_mcp_path = project_root / "run_mcp.py"
    server_cfg = {
        "command": str(sys.executable),
        "args": [str(run_mcp_path)],
        "env": {"PYTHONIOENCODING": "utf-8"},
    }

    if config_path:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_data = {}
        if config_path.exists():
            try:
                shutil.copy2(config_path, config_path.with_suffix(".json.bak"))
                with open(config_path, "r", encoding="utf-8") as f:
                    config_data = json.load(f)
            except Exception:
                pass
        config_data.setdefault("mcpServers", {})["github-seo-agent"] = server_cfg
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config_data, f, indent=2)
        print(f"[OK] Registered 'github-seo-agent' in {config_path}")

    print("\nCursor / Windsurf / Antigravity MCP JSON:")
    print(json.dumps({"mcpServers": {"github-seo-agent": server_cfg}}, indent=2))


if __name__ == "__main__":
    install_for_claude_desktop()
