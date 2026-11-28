#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""1-Click Skill Installer for GitHub SEO Agent (Antigravity, Claude Code, OpenClaw)."""

import shutil
from pathlib import Path


def install_agent_skill():
    project_root = Path(__file__).resolve().parent.parent
    source_skill = project_root / "skill" / "SKILL.md"
    if not source_skill.exists():
        print(f"Error: {source_skill} not found.")
        return

    target_dirs = [
        Path.home() / ".gemini" / "config" / "skills" / "github-seo-agent",
        Path.home() / ".claude" / "skills" / "github-seo-agent",
        project_root / ".skills" / "github-seo-agent",
    ]

    installed = []
    for target in target_dirs:
        try:
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_skill, target / "SKILL.md")
            installed.append(str(target))
        except Exception:
            pass

    print("GitHub SEO Agent Skill Installer:")
    for p in installed:
        print(f"  [OK] {p}")


if __name__ == "__main__":
    install_agent_skill()
