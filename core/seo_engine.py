import os
import re
import json
from typing import Dict, Any, List, Optional

class GitHubSEOAgent:
    """
    A self-contained GitHub SEO engine.
    """

    def __init__(self, repo_owner: str, repo_name: str, repo_dir: Optional[str] = None):
        self.repo_owner = repo_owner
        self.repo_name = repo_name
        self.repo_dir = repo_dir
        # Default generic keywords. Example specific keywords (e.g. for linkedin-agent):
        # [{'keyword': 'linkedin automation', 'volume': 8000, 'difficulty': 'medium'}, ...]
        self.keywords = [
            {'keyword': 'open-source', 'volume': 'high', 'difficulty': 'low'},
            {'keyword': 'github', 'volume': 'high', 'difficulty': 'low'},
            {'keyword': 'developer-tools', 'volume': 'high', 'difficulty': 'medium'},
            {'keyword': 'automation', 'volume': 'high', 'difficulty': 'medium'},
            {'keyword': 'python', 'volume': 'high', 'difficulty': 'low'},
            {'keyword': 'cli', 'volume': 'medium', 'difficulty': 'low'}
        ]

    def audit_repository(self) -> Dict[str, Any]:
        """Audits the local repo directory for SEO and community health."""
        score = 0
        max_score = 100
        checklist = []
        
        has_readme = False
        readme_rich = False
        has_badges = False
        has_ci = False
        has_issue_templates = False
        has_contributing = False
        has_security = False
        has_comparison = False
        has_license = False
        has_mermaid = False
        has_llms_txt = False
        has_code_examples = False

        keywords_found = []
        keywords_missing = []

        if self.repo_dir and os.path.exists(self.repo_dir) and os.path.isdir(self.repo_dir):
            readme_path = os.path.join(self.repo_dir, 'README.md')
            if os.path.exists(readme_path):
                has_readme = True
                try:
                    with open(readme_path, 'r', encoding='utf-8', errors='replace') as f:
                        content = f.read()
                        if len(content.encode('utf-8')) > 500:
                            readme_rich = True
                        
                        badges = re.findall(r'img\.shields\.io', content)
                        if len(badges) >= 4:
                            has_badges = True
                            
                        if 'vs' in content.lower() or 'comparison' in content.lower() or 'competitor' in content.lower():
                            has_comparison = True
                        if '```mermaid' in content.lower():
                            has_mermaid = True
                        if '```' in content:
                            has_code_examples = True

                        content_lower = content.lower()
                        for k in self.keywords:
                            kw = (k.get('keyword', '') if isinstance(k, dict) else str(k)).lower()
                            if kw:
                                if kw in content_lower:
                                    keywords_found.append(kw)
                                else:
                                    keywords_missing.append(kw)
                except Exception:
                    pass

            if os.path.exists(os.path.join(self.repo_dir, 'llms.txt')) or os.path.exists(os.path.join(self.repo_dir, 'run_mcp.py')):
                has_llms_txt = True

            workflows_dir = os.path.join(self.repo_dir, '.github', 'workflows')
            if os.path.exists(workflows_dir) and os.path.isdir(workflows_dir):
                try:
                    if any(f.lower().endswith(('.yml', '.yaml')) for f in os.listdir(workflows_dir)):
                        has_ci = True
                except Exception:
                    pass
                
            github_dir = os.path.join(self.repo_dir, '.github')
            github_files = []
            if os.path.exists(github_dir) and os.path.isdir(github_dir):
                try:
                    github_files = [f.lower() for f in os.listdir(github_dir)]
                except Exception:
                    pass

            issue_template_dir = os.path.join(self.repo_dir, '.github', 'ISSUE_TEMPLATE')
            if os.path.exists(issue_template_dir) and os.path.isdir(issue_template_dir):
                try:
                    if len(os.listdir(issue_template_dir)) > 0:
                        has_issue_templates = True
                except Exception:
                    pass
            if not has_issue_templates and any(f.startswith(('issue_template', 'pull_request_template')) for f in github_files):
                has_issue_templates = True

            try:
                root_files = [f.lower() for f in os.listdir(self.repo_dir)]
                all_candidate_files = root_files + github_files
                if any(f.startswith('contributing') for f in all_candidate_files):
                    has_contributing = True
                if any(f.startswith('security') for f in all_candidate_files):
                    has_security = True
                if any(f.startswith('license') for f in all_candidate_files):
                    has_license = True
                if not has_issue_templates and any(f.startswith(('issue_template', 'pull_request_template')) for f in root_files):
                    has_issue_templates = True
            except Exception:
                pass

        if has_readme: score += 10; checklist.append('README.md exists')
        if readme_rich: score += 15; checklist.append('README.md is rich (>500 bytes)')
        if has_badges: score += 10; checklist.append('Contains >=4 shields.io badges')
        if has_ci: score += 15; checklist.append('GitHub Actions CI workflow exists')
        if has_issue_templates: score += 10; checklist.append('Issue/PR templates exist')
        if has_contributing: score += 10; checklist.append('CONTRIBUTING.md exists')
        if has_security: score += 10; checklist.append('SECURITY.md exists')
        if has_comparison: score += 10; checklist.append('Comparison/competitor section in README')
        if has_license: score += 10; checklist.append('LICENSE file exists')

        grade = 'F'
        if score >= 90: grade = 'A+'
        elif score >= 80: grade = 'A'
        elif score >= 70: grade = 'B'
        elif score >= 60: grade = 'C'
        elif score >= 50: grade = 'D'

        recommended_topics = [
            k.get('keyword', str(k)) if isinstance(k, dict) else str(k)
            for k in self.keywords
        ]

        return {
            'score': score,
            'grade': grade,
            'checklist': checklist,
            'recommended_topics': [t for t in recommended_topics if t],
            'keywords_found': keywords_found,
            'keywords_missing': keywords_missing,
            'geo_readiness': {
                'has_mermaid_architecture': has_mermaid,
                'has_comparison_table': has_comparison,
                'has_code_examples': has_code_examples,
                'has_ai_discovery_entry': has_llms_txt,
            },
            'introspection': self.introspect_repository(),
        }

    def introspect_repository(self) -> Dict[str, Any]:
        """Inspects repository manifests and README to extract real stack and features."""
        tech_stack: List[str] = []
        features: List[str] = []
        detected_name = self.repo_name
        tagline = ""

        if self.repo_dir and os.path.isdir(self.repo_dir):
            pkg_path = os.path.join(self.repo_dir, 'package.json')
            if os.path.exists(pkg_path):
                tech_stack.append("Node.js")
                try:
                    with open(pkg_path, 'r', encoding='utf-8') as f:
                        pkg = json.load(f)
                        if pkg.get('description'):
                            tagline = pkg['description']
                except Exception:
                    pass
            if os.path.exists(os.path.join(self.repo_dir, 'requirements.txt')) or os.path.exists(os.path.join(self.repo_dir, 'pyproject.toml')):
                tech_stack.append("Python")
            if os.path.exists(os.path.join(self.repo_dir, 'Cargo.toml')):
                tech_stack.append("Rust")

            readme_path = os.path.join(self.repo_dir, 'README.md')
            if os.path.exists(readme_path):
                try:
                    with open(readme_path, 'r', encoding='utf-8', errors='replace') as f:
                        for line in f:
                            s = line.strip()
                            if s.startswith('# ') and detected_name == self.repo_name:
                                detected_name = s[2:].strip()[:80]
                            elif s.startswith(('- ', '* ')) and len(features) < 6 and len(s) > 10:
                                features.append(s[2:].strip()[:120])
                except Exception:
                    pass

        return {
            'project_name': detected_name,
            'tagline': tagline or f"Open-source {self.repo_name} automation and developer tooling.",
            'tech_stack': tech_stack or ["Python"],
            'features': features,
        }

    def set_keywords(self, keywords: List[Dict]):
        """Sets the target keywords for SEO optimization."""
        self.keywords = keywords

    def get_top_keywords(self) -> List[Dict]:
        """Returns configured target keywords."""
        return self.keywords

    def generate_optimized_readme(self, project_name: str, tagline: str, features: List[str], tech_stack: List[str]) -> str:
        """Generates a search-optimized README template."""
        topics = ", ".join([k.get('keyword', '') for k in self.keywords if k.get('keyword')]) or "developer tools and open-source automation"
        features_list = "\n".join([f"- {feat}" for feat in features])
        tech_list = "\n".join([f"- {tech}" for tech in tech_stack])

        lines = [
            f"# {project_name}",
            "",
            f"> {tagline}",
            "",
            f"![GitHub stars](https://img.shields.io/github/stars/{self.repo_owner}/{self.repo_name}?style=social)",
            f"![GitHub forks](https://img.shields.io/github/forks/{self.repo_owner}/{self.repo_name}?style=social)",
            f"![License](https://img.shields.io/github/license/{self.repo_owner}/{self.repo_name})",
            f"![CI](https://img.shields.io/github/actions/workflow/status/{self.repo_owner}/{self.repo_name}/ci.yml?branch=main)",
            "",
            "## Overview",
            f"{project_name} is designed to help with {topics}.",
            "",
            "## Features",
            features_list,
            "",
            "## Tech Stack",
            tech_list,
            "",
            "## Comparison",
            f"| Feature | {project_name} | Alternatives |",
            "|---|---|---|",
            "| Speed | Fast | Slow |",
            "| Open Source | Yes | No |",
            "",
            "## License",
            "MIT License",
        ]
        return "\n".join(lines)

    def generate_launch_pack(self, channel: str = 'all') -> Dict[str, str]:
        """Generates rich, multi-paragraph curated launch copy grounded in repo introspection."""
        main_kw = self.keywords[0]['keyword'] if self.keywords else 'open-source'
        info = self.introspect_repository()
        repo_url = f"https://github.com/{self.repo_owner}/{self.repo_name}"
        stack_str = ", ".join(info.get("tech_stack") or ["Python"])
        features_bullets = "\n".join(f"- {feat}" for feat in (info.get("features") or [f"Automated {main_kw} audit & workflows", "Zero vendor lock-in", "CLI + FastAPI + MCP Server"])[:4])

        packs = {
            'hacker_news': (
                f"Show HN: {self.repo_name} - An open-source tool for {main_kw}\n\n"
                f"{info['tagline']}\n\n"
                f"What it solves ({stack_str}):\n{features_bullets}\n\n"
                f"Quick Start:\ngit clone {repo_url}\npip install -r requirements.txt\n\n"
                f"Feedback on the architecture and edge cases is welcome: {repo_url}"
            ),
            'reddit': (
                f"Title: I built {self.repo_name} to solve {main_kw} problems without paid SaaS lock-in\n\n"
                f"Hey folks — I built {self.repo_name} ({stack_str}) so developers can audit and ship {main_kw} workflows locally.\n\n"
                f"Highlights:\n{features_bullets}\n\n"
                f"Repo (MIT): {repo_url}"
            ),
            'twitter_thread': (
                f"1/ Introducing {self.repo_name} — open-source {main_kw} engine built on {stack_str}.\n\n"
                f"2/ What it ships out of the box:\n{features_bullets}\n\n"
                f"3/ Star & try it locally: {repo_url}"
            ),
            'product_hunt': (
                f"{self.repo_name} — {info['tagline']}\n\n"
                f"Built with {stack_str}.\n\nKey Features:\n{features_bullets}\n\nOpen-source on GitHub: {repo_url}"
            ),
            'release_notes': (
                f"# Release Notes — {self.repo_name}\n\n"
                f"Stack: {stack_str}\n\n## What's Included\n{features_bullets}\n\n"
                f"Full source: {repo_url}"
            ),
        }
        if channel != 'all' and channel in packs:
            return {channel: packs[channel]}
        return packs

    def generate_community_health_files(self) -> Dict[str, Any]:
        """Creates production-ready GitHub community health file contents."""
        return {
            '.github/workflows/ci.yml': (
                "name: CI\n\non:\n  push:\n    branches: [ \"main\" ]\n  pull_request:\n    branches: [ \"main\" ]\n\n"
                "jobs:\n  build:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n"
                "      - name: Set up Python 3.11\n        uses: actions/setup-python@v5\n        with:\n          python-version: '3.11'\n"
                "      - name: Install dependencies\n        run: |\n          python -m pip install --upgrade pip\n          pip install -r requirements.txt\n          pip install pytest httpx\n"
                "      - name: Run tests\n        run: pytest -v\n"
            ),
            '.github/ISSUE_TEMPLATE/bug_report.md': (
                "---\nname: Bug report\nabout: Create a report to help us improve\ntitle: '[BUG] '\nlabels: bug\n---\n\n"
                "## Describe the bug\nA clear description of what happened.\n\n## Steps to Reproduce\n1. ...\n\n## Expected Behavior\n...\n"
            ),
            '.github/pull_request_template.md': (
                "## Description\n\nFixes # (issue)\n\n## Checklist\n- [ ] Tests pass locally (`pytest`)\n- [ ] Docs updated if applicable\n"
            ),
            'CONTRIBUTING.md': (
                "# Contributing\n\nThank you for contributing!\n\n"
                "1. Fork the repository and create a feature branch.\n"
                "2. Install dependencies (`pip install -r requirements.txt`).\n"
                "3. Run `pytest` to confirm all tests pass before opening a Pull Request.\n"
            ),
            'SECURITY.md': (
                "# Security Policy\n\nPlease report security vulnerabilities privately via GitHub Security Advisories "
                "instead of opening a public issue. Include reproduction steps and impact assessment.\n"
            ),
            'CODE_OF_CONDUCT.md': (
                "# Code of Conduct\n\nWe follow the Contributor Covenant: be respectful, constructive, and collaborative across issues and PR reviews.\n"
            ),
        }

    def get_gh_cli_topics_command(self) -> str:
        """Returns the gh repo edit command for topics."""
        topics = [k['keyword'].replace(' ', '-') for k in self.keywords if 'keyword' in k]
        topics_str = ','.join(topics) if topics else 'open-source'
        return f"gh repo edit {self.repo_owner}/{self.repo_name} --add-topic {topics_str}"
