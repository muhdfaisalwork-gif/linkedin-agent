---
name: github-seo-agent
description: >
  Standalone GitHub SEO & GEO Discoverability Studio. Use when auditing repository SEO
  readiness, generating AI launch copy (Show HN, Reddit, X, Product Hunt, Release Notes),
  optimizing README.md with AntiSlopLinter, or linking via MCP HTTP/Stdio and A2A.
metadata:
  author: Muhd Faisal
  homepage: https://github.com/muhdfaisalwork-gif/linkedin-agent
  version: 1.0.2
compatibility:
  - Antigravity
  - Claude Code
  - Cursor
  - Windsurf
  - OpenClaw
---

# GitHub SEO Agent Skill

Open-source repository discoverability engine with codebase introspection, GEO checks, SQLite WAL audit drift history, `AntiSlopLinter`, and **23 supported LLM API providers**.

## Linking Endpoints (Any Agent / IDE)
- **MCP Stdio**: `python run_mcp.py`
- **MCP HTTP (JSON-RPC 2.0)**: `POST http://127.0.0.1:8500/mcp` (`GET /mcp`)
- **A2A Agent Card**: `GET http://127.0.0.1:8500/.well-known/agent.json`
- **A2A Task Dispatch**: `POST http://127.0.0.1:8500/a2a` (`method: "tasks/send"`)
- **REST Providers & History**: `GET /api/providers`, `GET /api/audit/history`

## MCP Tools
1. `audit_repo_seo` — Full SEO + GEO readiness score (0–100), keyword coverage, and codebase introspection.
2. `generate_launch_pack` — Multi-channel launch copy (`hacker_news`, `reddit`, `twitter_thread`, `product_hunt`, `release_notes`) with optional `use_ai`, `angle`, `model`.
3. `generate_community_files` — `CONTRIBUTING.md`, `SECURITY.md`, CI workflow, and issue/PR templates.
4. `generate_readme` — Shield badge, install/architecture, and keyword-optimized `README.md`.
