import os
import time
import requests
from typing import Dict, Optional, List
from core.linter import AntiSlopLinter
from core.llm_client import UniversalSEOLLMClient


class AISynthesizer:
    """
    AI Synthesizer for generating launch copy and pitches across OpenRouter and 22+ other
    LLM API providers (OpenAI, Anthropic, Gemini, Ollama, Groq, DeepSeek, xAI, Mistral,
    Together, Fireworks, Cerebras, NVIDIA NIM, OmniRoute, LM Studio, vLLM, Custom /v1).
    """

    DEFAULT_FALLBACKS = [
        'google/gemma-4-31b-it:free',
        'nvidia/nemotron-3.5-lightning:free',
        'google/gemma-4-26b-a4b-it:free',
        'nvidia/nemotron-3-super-120b-a12b:free',
        'qwen/qwen3.8-27b:free',
        'inclusionai/ling-3.0-flash-sante:free'
    ]

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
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

        self.provider = (
            provider
            or os.environ.get("SEO_LLM_PROVIDER")
            or os.environ.get("LLM_PROVIDER")
            or "openrouter"
        ).strip().lower()
        self.base_url = base_url
        self._explicit_api_key = api_key
        self._explicit_model = model
        self.api_key = api_key or os.environ.get('OPENROUTER_API_KEY')
        self.model = model or ('google/gemma-4-31b-it:free' if self.provider == 'openrouter' else None)

    def _dispatch_llm(self, messages: List[Dict[str, str]], temperature: float = 0.7, max_tokens: int = 2048) -> Dict:
        if self.provider == "openrouter":
            return self._call_openrouter(messages, temperature=temperature, max_tokens=max_tokens)
        client = UniversalSEOLLMClient(
            provider=self.provider,
            api_key=self._explicit_api_key,
            model=self._explicit_model,
            base_url=self.base_url,
        )
        return client.chat_completion(messages, temperature=temperature, max_tokens=max_tokens)

    def _call_openrouter(self, messages: List[Dict[str, str]], temperature: float = 0.7, max_tokens: int = 2048) -> Dict:
        if not self.api_key:
            return {"error": "No OPENROUTER_API_KEY provided."}
            
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://github.com/github-seo-agent", 
            "X-Title": "GitHub SEO Agent",
            "Content-Type": "application/json"
        }
        
        models_to_try = [self.model] + [m for m in self.DEFAULT_FALLBACKS if m != self.model]
        last_error = "All models failed or timed out."
        
        for model in models_to_try:
            payload = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens
            }
            
            retries = 2
            for attempt in range(retries):
                try:
                    response = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload, timeout=25)
                    if response.status_code == 200:
                        try:
                            data = response.json()
                            choices = data.get('choices', [])
                            if choices and isinstance(choices, list) and len(choices) > 0:
                                choice = choices[0]
                                msg = choice.get('message', {})
                                content = msg.get('content') or msg.get('reasoning') or choice.get('text') or ''
                                if content:
                                    return {"result": content, "model_used": model}
                        except Exception as parse_err:
                            last_error = f"Parse error on {model}: {parse_err}"
                            break
                    elif response.status_code in [429, 502, 503]:
                        resp_text = response.text.lower()
                        # If daily account quota is exceeded, retry on same model will never work
                        if 'daily' in resp_text or 'limit exceeded' in resp_text:
                            last_error = f"Daily limit reached for {model}"
                            break
                        time.sleep(1.0 + (1.5 ** attempt))
                        continue
                    else:
                        last_error = f"HTTP {response.status_code} on {model}"
                        break # Other errors, try next model
                except requests.exceptions.RequestException as req_err:
                    last_error = str(req_err)
                    time.sleep(1.0)
                    continue
                    
        return {"error": last_error}

    def synthesize_launch_copy(self, repo_url: str, project_name: str, features: List[str], channel: str, angle: str = '') -> Dict:
        """Generates launch copy for a specific channel and scrubs AI slop via AntiSlopLinter."""
        prompt = (
            f"Write an authentic, technical launch post for {project_name} on {channel}. "
            f"URL: {repo_url}. Features: {', '.join(features)}. Angle: {angle}. "
            "Use plain verbs, concrete facts, and zero hype buzzwords."
        )
        messages = [{"role": "user", "content": prompt}]
        raw_res = self._dispatch_llm(messages)
        if "result" in raw_res and raw_res["result"]:
            linted = AntiSlopLinter.lint_and_clean(raw_res["result"])
            raw_res["result"] = linted["cleaned_text"]
            raw_res["lint_score"] = linted["score"]
            raw_res["lint_violations"] = linted["violations"]
        return raw_res

    def synthesize_readme_pitch(self, project_name: str, tagline: str, focus_area: str) -> Dict:
        """Generates hero pitch copy for the README and scrubs AI slop."""
        prompt = (
            f"Write a crisp, concrete hero pitch for a GitHub README. Project: {project_name}. "
            f"Tagline: {tagline}. Focus area: {focus_area}. Avoid hype buzzwords."
        )
        messages = [{"role": "user", "content": prompt}]
        raw_res = self._dispatch_llm(messages)
        if "result" in raw_res and raw_res["result"]:
            linted = AntiSlopLinter.lint_and_clean(raw_res["result"])
            raw_res["result"] = linted["cleaned_text"]
            raw_res["lint_score"] = linted["score"]
            raw_res["lint_violations"] = linted["violations"]
        return raw_res
