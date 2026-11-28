"""Universal Multi-Provider LLM Client for GitHub SEO Agent (23 providers + fallback chain)."""
import os
import time
import requests
from typing import Any, Dict, List, Optional

PROVIDER_CATALOG: Dict[str, Dict[str, Any]] = {
    "openrouter": {
        "id": "openrouter",
        "label": "OpenRouter (Free + Commercial Meta-Router)",
        "protocol": "openrouter",
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
        "model_env": "OPENROUTER_MODEL",
        "base_url_env": "OPENROUTER_BASE_URL",
        "default_model": "google/gemma-4-31b-it:free",
        "supports_free_tier": True,
        "local": False,
        "requires_key": True,
    },
    "openai": {
        "id": "openai",
        "label": "OpenAI (Direct API)",
        "protocol": "openai_compatible",
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
        "model_env": "OPENAI_MODEL",
        "base_url_env": "OPENAI_BASE_URL",
        "default_model": "gpt-4o",
        "supports_free_tier": False,
        "local": False,
        "requires_key": True,
    },
    "anthropic": {
        "id": "anthropic",
        "label": "Anthropic Claude (Messages API)",
        "protocol": "anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "api_key_env": "ANTHROPIC_API_KEY",
        "model_env": "ANTHROPIC_MODEL",
        "base_url_env": "ANTHROPIC_BASE_URL",
        "default_model": "claude-3-5-sonnet-20241022",
        "supports_free_tier": False,
        "local": False,
        "requires_key": True,
    },
    "gemini": {
        "id": "gemini",
        "label": "Google Gemini (Direct API)",
        "protocol": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "api_key_env": "GEMINI_API_KEY",
        "model_env": "GEMINI_MODEL",
        "base_url_env": "GEMINI_BASE_URL",
        "default_model": "gemini-2.0-flash",
        "supports_free_tier": True,
        "local": False,
        "requires_key": True,
    },
    "ollama": {
        "id": "ollama",
        "label": "Ollama (Local Machine Models)",
        "protocol": "ollama",
        "base_url": "http://localhost:11434",
        "api_key_env": "OLLAMA_API_KEY",
        "model_env": "OLLAMA_MODEL",
        "base_url_env": "OLLAMA_BASE_URL",
        "default_model": "llama3.2:latest",
        "supports_free_tier": True,
        "local": True,
        "requires_key": False,
    },
    "groq": {
        "id": "groq",
        "label": "Groq (Ultra-Fast LPU Inference)",
        "protocol": "openai_compatible",
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "model_env": "GROQ_MODEL",
        "base_url_env": "GROQ_BASE_URL",
        "default_model": "llama-3.3-70b-versatile",
        "supports_free_tier": True,
        "local": False,
        "requires_key": True,
    },
    "deepseek": {
        "id": "deepseek",
        "label": "DeepSeek (V3 / R1 API)",
        "protocol": "openai_compatible",
        "base_url": "https://api.deepseek.com/v1",
        "api_key_env": "DEEPSEEK_API_KEY",
        "model_env": "DEEPSEEK_MODEL",
        "base_url_env": "DEEPSEEK_BASE_URL",
        "default_model": "deepseek-chat",
        "supports_free_tier": False,
        "local": False,
        "requires_key": True,
    },
    "xai": {
        "id": "xai",
        "label": "xAI (Grok API)",
        "protocol": "openai_compatible",
        "base_url": "https://api.x.ai/v1",
        "api_key_env": "XAI_API_KEY",
        "model_env": "XAI_MODEL",
        "base_url_env": "XAI_BASE_URL",
        "default_model": "grok-3-mini",
        "supports_free_tier": False,
        "local": False,
        "requires_key": True,
    },
    "mistral": {
        "id": "mistral",
        "label": "Mistral AI",
        "protocol": "openai_compatible",
        "base_url": "https://api.mistral.ai/v1",
        "api_key_env": "MISTRAL_API_KEY",
        "model_env": "MISTRAL_MODEL",
        "base_url_env": "MISTRAL_BASE_URL",
        "default_model": "mistral-small-latest",
        "supports_free_tier": True,
        "local": False,
        "requires_key": True,
    },
    "together": {
        "id": "together",
        "label": "Together AI",
        "protocol": "openai_compatible",
        "base_url": "https://api.together.xyz/v1",
        "api_key_env": "TOGETHER_API_KEY",
        "model_env": "TOGETHER_MODEL",
        "base_url_env": "TOGETHER_BASE_URL",
        "default_model": "meta-llama/Llama-3.3-70B-Instruct-Turbo",
        "supports_free_tier": False,
        "local": False,
        "requires_key": True,
    },
    "fireworks": {
        "id": "fireworks",
        "label": "Fireworks AI",
        "protocol": "openai_compatible",
        "base_url": "https://api.fireworks.ai/inference/v1",
        "api_key_env": "FIREWORKS_API_KEY",
        "model_env": "FIREWORKS_MODEL",
        "base_url_env": "FIREWORKS_BASE_URL",
        "default_model": "accounts/fireworks/models/llama-v3p3-70b-instruct",
        "supports_free_tier": False,
        "local": False,
        "requires_key": True,
    },
    "cerebras": {
        "id": "cerebras",
        "label": "Cerebras Inference",
        "protocol": "openai_compatible",
        "base_url": "https://api.cerebras.ai/v1",
        "api_key_env": "CEREBRAS_API_KEY",
        "model_env": "CEREBRAS_MODEL",
        "base_url_env": "CEREBRAS_BASE_URL",
        "default_model": "llama-3.3-70b",
        "supports_free_tier": True,
        "local": False,
        "requires_key": True,
    },
    "nvidia": {
        "id": "nvidia",
        "label": "NVIDIA NIM",
        "protocol": "openai_compatible",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "api_key_env": "NVIDIA_API_KEY",
        "model_env": "NVIDIA_MODEL",
        "base_url_env": "NVIDIA_BASE_URL",
        "default_model": "nvidia/llama-3.3-nemotron-super-49b-v1",
        "supports_free_tier": True,
        "local": False,
        "requires_key": True,
    },
    "perplexity": {
        "id": "perplexity",
        "label": "Perplexity (Sonar API)",
        "protocol": "openai_compatible",
        "base_url": "https://api.perplexity.ai",
        "api_key_env": "PERPLEXITY_API_KEY",
        "model_env": "PERPLEXITY_MODEL",
        "base_url_env": "PERPLEXITY_BASE_URL",
        "default_model": "sonar",
        "supports_free_tier": False,
        "local": False,
        "requires_key": True,
    },
    "sambanova": {
        "id": "sambanova",
        "label": "SambaNova Cloud",
        "protocol": "openai_compatible",
        "base_url": "https://api.sambanova.ai/v1",
        "api_key_env": "SAMBANOVA_API_KEY",
        "model_env": "SAMBANOVA_MODEL",
        "base_url_env": "SAMBANOVA_BASE_URL",
        "default_model": "Meta-Llama-3.3-70B-Instruct",
        "supports_free_tier": True,
        "local": False,
        "requires_key": True,
    },
    "huggingface": {
        "id": "huggingface",
        "label": "HuggingFace Inference Router",
        "protocol": "openai_compatible",
        "base_url": "https://router.huggingface.co/v1",
        "api_key_env": "HF_TOKEN",
        "model_env": "HUGGINGFACE_MODEL",
        "base_url_env": "HUGGINGFACE_BASE_URL",
        "default_model": "Qwen/Qwen2.5-72B-Instruct",
        "supports_free_tier": True,
        "local": False,
        "requires_key": True,
    },
    "venice": {
        "id": "venice",
        "label": "Venice AI",
        "protocol": "openai_compatible",
        "base_url": "https://api.venice.ai/api/v1",
        "api_key_env": "VENICE_API_KEY",
        "model_env": "VENICE_MODEL",
        "base_url_env": "VENICE_BASE_URL",
        "default_model": "llama-3.3-70b",
        "supports_free_tier": False,
        "local": False,
        "requires_key": True,
    },
    "omniroute": {
        "id": "omniroute",
        "label": "OmniRoute AI Gateway (350+ Providers)",
        "protocol": "openai_compatible",
        "base_url": "http://localhost:20128/v1",
        "api_key_env": "OMNIROUTE_API_KEY",
        "model_env": "OMNIROUTE_MODEL",
        "base_url_env": "OMNIROUTE_BASE_URL",
        "default_model": "auto",
        "supports_free_tier": True,
        "local": True,
        "requires_key": False,
    },
    "freellmapi": {
        "id": "freellmapi",
        "label": "FreeLLMAPI (Multi-Provider /v1)",
        "protocol": "openai_compatible",
        "base_url": "https://api.freellmapi.com/v1",
        "api_key_env": "FREELLMAPI_API_KEY",
        "model_env": "FREELLMAPI_MODEL",
        "base_url_env": "FREELLMAPI_BASE_URL",
        "default_model": "auto",
        "supports_free_tier": True,
        "local": False,
        "requires_key": True,
    },
    "lmstudio": {
        "id": "lmstudio",
        "label": "LM Studio (Local OpenAI Server)",
        "protocol": "openai_compatible",
        "base_url": "http://localhost:1234/v1",
        "api_key_env": "LMSTUDIO_API_KEY",
        "model_env": "LMSTUDIO_MODEL",
        "base_url_env": "LMSTUDIO_BASE_URL",
        "default_model": "local-model",
        "supports_free_tier": True,
        "local": True,
        "requires_key": False,
    },
    "vllm": {
        "id": "vllm",
        "label": "vLLM Local Serving Engine",
        "protocol": "openai_compatible",
        "base_url": "http://localhost:8001/v1",
        "api_key_env": "VLLM_API_KEY",
        "model_env": "VLLM_MODEL",
        "base_url_env": "VLLM_BASE_URL",
        "default_model": "local-model",
        "supports_free_tier": True,
        "local": True,
        "requires_key": False,
    },
    "litellm": {
        "id": "litellm",
        "label": "LiteLLM Proxy (Bedrock / Vertex / Azure)",
        "protocol": "openai_compatible",
        "base_url": "http://localhost:4000/v1",
        "api_key_env": "LITELLM_API_KEY",
        "model_env": "LITELLM_MODEL",
        "base_url_env": "LITELLM_BASE_URL",
        "default_model": "gpt-4o-mini",
        "supports_free_tier": False,
        "local": True,
        "requires_key": False,
    },
    "custom": {
        "id": "custom",
        "label": "Custom OpenAI-Compatible Endpoint (/v1)",
        "protocol": "openai_compatible",
        "base_url": "http://localhost:1234/v1",
        "api_key_env": "CUSTOM_API_KEY",
        "model_env": "CUSTOM_MODEL",
        "base_url_env": "CUSTOM_BASE_URL",
        "default_model": "local-model",
        "supports_free_tier": True,
        "local": True,
        "requires_key": False,
    },
}


class UniversalSEOLLMClient:
    """Supports all 23 LLM providers and automatic cross-provider failover with zero heavy SDK deps."""

    def __init__(
        self,
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.provider = (
            provider
            or os.environ.get("SEO_LLM_PROVIDER")
            or os.environ.get("LLM_PROVIDER")
            or "openrouter"
        ).strip().lower()
        self._explicit_api_key = api_key
        self._explicit_model = model
        self._explicit_base_url = base_url

    @staticmethod
    def list_supported_providers() -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for pid, meta in PROVIDER_CATALOG.items():
            key_env = meta["api_key_env"]
            model_env = meta["model_env"]
            base_env = meta["base_url_env"]
            configured = (not meta["requires_key"]) or bool(os.environ.get(key_env))
            out.append(
                {
                    "id": pid,
                    "label": meta["label"],
                    "protocol": meta["protocol"],
                    "base_url": os.environ.get(base_env) or meta["base_url"],
                    "default_model": os.environ.get(model_env) or meta["default_model"],
                    "api_key_env": key_env,
                    "supports_free_tier": meta["supports_free_tier"],
                    "local": meta["local"],
                    "requires_key": meta["requires_key"],
                    "configured": configured,
                }
            )
        return out

    def _resolve_config(self, provider_id: str, is_primary: bool = True) -> Dict[str, Any]:
        preset = PROVIDER_CATALOG.get(provider_id, PROVIDER_CATALOG["custom"])
        api_key = (
            self._explicit_api_key
            if (is_primary and self._explicit_api_key)
            else os.environ.get(preset["api_key_env"], "")
        )
        model = (
            self._explicit_model
            if (is_primary and self._explicit_model)
            else os.environ.get(preset["model_env"]) or preset["default_model"]
        )
        base_url = (
            self._explicit_base_url
            if (is_primary and self._explicit_base_url)
            else os.environ.get(preset["base_url_env"]) or preset["base_url"]
        ).rstrip("/")
        return {
            "provider": provider_id,
            "protocol": preset["protocol"],
            "api_key": api_key,
            "model": model,
            "base_url": base_url,
            "requires_key": preset["requires_key"],
        }

    def _call_single_provider(
        self,
        cfg: Dict[str, Any],
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> Dict[str, Any]:
        if cfg["requires_key"] and not cfg["api_key"]:
            return {"error": f"Missing API key for provider '{cfg['provider']}'."}

        protocol = cfg["protocol"]
        model = cfg["model"]
        base_url = cfg["base_url"]
        api_key = cfg["api_key"]

        try:
            if protocol == "anthropic":
                system_parts = [m["content"] for m in messages if m.get("role") == "system"]
                chat_msgs = [m for m in messages if m.get("role") != "system"]
                payload: Dict[str, Any] = {
                    "model": model,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "messages": chat_msgs,
                }
                if system_parts:
                    payload["system"] = "\n".join(system_parts)
                headers = {
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                }
                res = requests.post(f"{base_url}/messages", headers=headers, json=payload, timeout=30)
                if res.status_code != 200:
                    return {"error": f"HTTP {res.status_code} on anthropic ({model})"}
                data = res.json()
                blocks = data.get("content", [])
                text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
                return {"result": text, "model_used": model, "provider": cfg["provider"]} if text else {"error": "Empty anthropic response."}

            if protocol == "gemini":
                contents = []
                for m in messages:
                    role = "model" if m.get("role") == "assistant" else "user"
                    contents.append({"role": role, "parts": [{"text": m.get("content", "")}]})
                payload = {
                    "contents": contents,
                    "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
                }
                url = f"{base_url}/models/{model}:generateContent?key={api_key}"
                res = requests.post(url, json=payload, timeout=30)
                if res.status_code != 200:
                    return {"error": f"HTTP {res.status_code} on gemini ({model})"}
                data = res.json()
                cands = data.get("candidates", [])
                if cands:
                    parts = cands[0].get("content", {}).get("parts", [])
                    text = "".join(p.get("text", "") for p in parts)
                    if text:
                        return {"result": text, "model_used": model, "provider": cfg["provider"]}
                return {"error": "Empty gemini response."}

            if protocol == "ollama":
                payload = {
                    "model": model,
                    "messages": messages,
                    "stream": False,
                    "options": {"temperature": temperature, "num_predict": max_tokens},
                }
                res = requests.post(f"{base_url}/api/chat", json=payload, timeout=60)
                if res.status_code != 200:
                    return {"error": f"HTTP {res.status_code} on ollama ({model})"}
                data = res.json()
                text = data.get("message", {}).get("content", "")
                return {"result": text, "model_used": model, "provider": cfg["provider"]} if text else {"error": "Empty ollama response."}

            # OpenAI-compatible or OpenRouter
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            if cfg["provider"] == "openrouter":
                headers["HTTP-Referer"] = "https://github.com/muhdfaisalwork-gif/linkedin-agent"
                headers["X-Title"] = "GitHub SEO Agent"
            payload = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            for attempt in range(2):
                res = requests.post(f"{base_url}/chat/completions", headers=headers, json=payload, timeout=30)
                if res.status_code == 200:
                    data = res.json()
                    choices = data.get("choices", [])
                    if choices:
                        msg = choices[0].get("message", {})
                        content = msg.get("content") or msg.get("reasoning") or msg.get("reasoning_content") or choices[0].get("text") or ""
                        if content:
                            return {"result": content, "model_used": model, "provider": cfg["provider"]}
                    return {"error": f"Empty choices from {cfg['provider']} ({model})"}
                if res.status_code in (429, 502, 503) and attempt == 0:
                    time.sleep(0.5)
                    continue
                return {"error": f"HTTP {res.status_code} on {cfg['provider']} ({model})"}
        except Exception as exc:
            return {"error": str(exc)}

        return {"error": f"Failed on {cfg['provider']}"}

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> Dict[str, Any]:
        raw_fallbacks = os.environ.get("SEO_LLM_FALLBACK_PROVIDERS") or os.environ.get("LLM_FALLBACK_PROVIDERS") or ""
        chain = [self.provider]
        for fb in raw_fallbacks.split(","):
            fb_id = fb.strip().lower()
            if fb_id and fb_id not in chain:
                chain.append(fb_id)

        last_err = "All providers failed."
        for idx, pid in enumerate(chain):
            cfg = self._resolve_config(pid, is_primary=(idx == 0))
            res = self._call_single_provider(cfg, messages, temperature=temperature, max_tokens=max_tokens)
            if "result" in res and res["result"]:
                return res
            last_err = res.get("error", last_err)
        return {"error": last_err}
