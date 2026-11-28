---
name: linkedin-nexus-agent
description: >
  Autonomous LinkedIn Studio, Career Engine & Multi-Agent Hub. MUST USE when the user asks to
  write, audit, schedule, or queue LinkedIn posts; scan live feeds; inspect URLs cleanly;
  tailor CVs (CRDM/CJDM); audit profile alignment; switch across 23+ LLM API providers; or
  link/invoke any external MCP, A2A, or Webhook AI agent.
metadata:
  author: Muhd Faisal
  homepage: https://github.com/muhdfaisalwork-gif/linkedin-agent
  version: 1.0.3
compatibility:
  - Antigravity
  - Claude Code
  - Cursor
  - Windsurf
  - OpenClaw
---

# LinkedIn Nexus Agent Skill

Autonomous LinkedIn Studio with **23 LLM API providers**, **82-Rule Humanizer Gate + Biber Stylometry**, **Verified Story Bank Receipts**, **Dual-LLM Quarantine**, **HITL SHA-256 Approval Queue**, **CV Tailoring Engine**, and **Universal Any-Agent Linking (MCP + A2A + Webhooks)**.

## Universal Agent Endpoints
- **MCP Stdio**: `python run_mcp.py`
- **MCP HTTP (JSON-RPC 2.0)**: `POST http://127.0.0.1:8000/mcp`
- **A2A Agent Card**: `GET http://127.0.0.1:8000/.well-known/agent.json`
- **A2A Task Dispatch**: `POST http://127.0.0.1:8000/a2a`
- **External Agent Hub API**: `GET/POST /api/agents/*` (pre-linked with `github-seo-agent`)

## Core & Upgraded MCP Tools
1. `draft_linkedin_post` / `publish_linkedin_post` — 82-rule + Biber stylometry draft & HITL/REST `202611` publish.
2. `scan_linkedin_feed` / `inspect_linkedin_url` — Quarantined Reach feed & SSRF-protected URL reader.
3. `reply_to_comment` / `get_story_bank_receipts` / `check_agent_status`.
4. `list_hitl_approvals` / `review_hitl_intent` — SHA-256 locked Tier-3 human approval queue.
5. `tailor_cv_for_job` / `audit_profile_alignment` — CRDM/CJDM CV tailor & 2026 Profile Relevance auditor.
6. `list_linked_agents` / `register_external_agent` / `discover_agent_tools` / `invoke_external_agent` — Connect & invoke any MCP, A2A, or REST/Webhook agent safely with Dual-LLM Quarantine.
7. `audit_github_seo` / `generate_github_launch_pack` — GitHub discoverability helpers.
