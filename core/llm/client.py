import os
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv

load_dotenv()

from .providers import (
    BaseLLMProvider,
    OllamaProvider,
    OpenAIProvider,
    AnthropicProvider,
    GeminiProvider,
    OpenRouterProvider,
    CustomOpenAICompatibleProvider,
    PROVIDER_CATALOG,
    get_provider_preset,
    list_provider_catalog,
)


def _get_db_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    """Helper to fetch setting directly from database if available."""
    try:
        from core.db.database import get_connection
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT value FROM settings WHERE key = ? LIMIT 1", (key,))
        row = c.fetchone()
        conn.close()
        if row and row[0]:
            return row[0]
    except Exception:
        pass
    return default


class UniversalLLMClient:
    """
    Universal Multi-Model Provider Client:
    Supports native OpenRouter, OpenAI, Anthropic Claude, Google Gemini, Local Ollama,
    17+ cloud/gateway OpenAI-compatible presets (Groq, DeepSeek, xAI, Mistral, Together,
    Fireworks, Cerebras, NVIDIA NIM, Perplexity, SambaNova, HuggingFace, Venice, OmniRoute,
    FreeLLMAPI, LM Studio, vLLM, LiteLLM), and arbitrary Custom /v1 endpoints with automatic
    cross-provider failover.
    """

    def __init__(
        self,
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self._explicit_provider = provider
        self._explicit_api_key = api_key
        self._explicit_model = model
        self._explicit_base_url = base_url
        self._providers_cache: Dict[str, BaseLLMProvider] = {}

    @property
    def active_provider_name(self) -> str:
        if self._explicit_provider:
            return self._explicit_provider.lower()
        db_val = _get_db_setting("LLM_PROVIDER")
        env_val = os.getenv("LLM_PROVIDER")
        return (db_val or env_val or "openrouter").lower()

    def get_model_for_provider(self, provider: Optional[str] = None) -> str:
        prov = (provider or self.active_provider_name).lower()
        if self._explicit_model and prov == self.active_provider_name:
            return self._explicit_model
        if prov == "ollama":
            return _get_db_setting("OLLAMA_MODEL") or os.getenv("OLLAMA_MODEL") or "llama3.2:latest"
        preset = get_provider_preset(prov)
        if preset:
            model_env = preset["model_env"]
            return _get_db_setting(model_env) or os.getenv(model_env) or preset["default_model"]
        return _get_db_setting("OPENROUTER_MODEL") or os.getenv("OPENROUTER_MODEL") or "google/gemma-4-31b-it:free"

    @property
    def current_model(self) -> str:
        return self.get_model_for_provider(self.active_provider_name)

    def get_api_key_for_provider(self, provider: Optional[str] = None) -> Optional[str]:
        prov = (provider or self.active_provider_name).lower()
        if self._explicit_api_key and prov == self.active_provider_name:
            return self._explicit_api_key
        if prov == "ollama":
            return None
        preset = get_provider_preset(prov)
        if preset:
            key_env = preset["api_key_env"]
            return _get_db_setting(key_env) or os.getenv(key_env)
        return _get_db_setting("OPENROUTER_API_KEY") or os.getenv("OPENROUTER_API_KEY")

    def get_base_url_for_provider(self, provider: Optional[str] = None) -> Optional[str]:
        prov = (provider or self.active_provider_name).lower()
        if self._explicit_base_url and prov == self.active_provider_name:
            return self._explicit_base_url
        preset = get_provider_preset(prov)
        if preset:
            base_env = preset["base_url_env"]
            return _get_db_setting(base_env) or os.getenv(base_env) or preset["base_url"]
        return _get_db_setting("CUSTOM_BASE_URL") or os.getenv("CUSTOM_BASE_URL")

    @property
    def api_key(self) -> Optional[str]:
        return self.get_api_key_for_provider(self.active_provider_name)

    def get_fallback_providers(self) -> List[str]:
        raw = _get_db_setting("LLM_FALLBACK_PROVIDERS") or os.getenv("LLM_FALLBACK_PROVIDERS") or ""
        return [p.strip().lower() for p in raw.split(",") if p.strip()]

    def get_provider_instance(self, provider_name: Optional[str] = None) -> BaseLLMProvider:
        name = (provider_name or self.active_provider_name).lower()
        model = self.get_model_for_provider(name)
        key = self.get_api_key_for_provider(name)
        base_url = self.get_base_url_for_provider(name)

        if name == "ollama":
            return OllamaProvider(base_url=base_url or "http://localhost:11434", model=model)
        elif name == "openai":
            return OpenAIProvider(api_key=key, model=model)
        elif name == "anthropic":
            return AnthropicProvider(api_key=key, model=model)
        elif name == "gemini":
            return GeminiProvider(api_key=key, model=model)
        elif name == "openrouter":
            return OpenRouterProvider(api_key=key, model=model)

        preset = get_provider_preset(name)
        if preset and preset.get("protocol") == "openai_compatible":
            return CustomOpenAICompatibleProvider(
                base_url=base_url,
                api_key=key,
                model=model,
                provider_id=name,
                extra_headers=preset.get("extra_headers"),
            )

        if self._explicit_base_url and name != "openrouter":
            return CustomOpenAICompatibleProvider(
                base_url=self._explicit_base_url,
                api_key=key,
                model=model,
                provider_id=name,
            )

        return OpenRouterProvider(api_key=key, model=model)

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2048,
        response_format: Optional[Dict[str, str]] = None,
        fallback_providers: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Delegates chat completion to active provider with optional cross-provider failover."""
        primary = self.active_provider_name
        fallbacks = fallback_providers if fallback_providers is not None else self.get_fallback_providers()
        chain = [primary] + [fb for fb in fallbacks if fb and fb != primary]

        last_exc: Optional[Exception] = None
        for idx, prov_name in enumerate(chain):
            try:
                provider = self.get_provider_instance(prov_name)
                return provider.chat_completion(
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format=response_format,
                )
            except Exception as exc:
                last_exc = exc
                if idx + 1 < len(chain):
                    continue
                raise

        if last_exc:
            raise last_exc
        raise RuntimeError("No LLM provider available.")

    def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
    ) -> str:
        """Convenience text generation (uses cross-provider fallback chain when configured)."""
        messages: List[Dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        res = self.chat_completion(messages, temperature=temperature)
        return str(res.get("content", "")).strip()

    def get_available_free_models(self) -> List[str]:
        """Returns free models available via OpenRouter."""
        return OpenRouterProvider().list_models()

    def list_models_for_active_provider(self) -> List[str]:
        """Returns list of models for the active provider."""
        return self.get_provider_instance().list_models()

    def list_supported_providers(self) -> List[Dict[str, Any]]:
        """Returns the full catalog of supported LLM providers and their live configuration state."""
        catalog = list_provider_catalog()
        active = self.active_provider_name
        out: List[Dict[str, Any]] = []
        for entry in catalog:
            pid = entry["id"]
            key = self.get_api_key_for_provider(pid)
            model = self.get_model_for_provider(pid)
            base_url = self.get_base_url_for_provider(pid)
            out.append(
                {
                    **entry,
                    "active": pid == active,
                    "configured": (not entry.get("requires_key", True)) or bool(key),
                    "current_model": model,
                    "current_base_url": base_url,
                }
            )
        return out

    def test_provider_connection(
        self,
        provider_name: str,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Performs a lightweight connectivity / model discovery check against a provider."""
        temp_client = UniversalLLMClient(
            provider=provider_name,
            api_key=api_key,
            model=model,
            base_url=base_url,
        )
        inst = temp_client.get_provider_instance(provider_name)
        preset = get_provider_preset(provider_name) or {}
        if preset.get("requires_key") and not (api_key or temp_client.get_api_key_for_provider(provider_name)):
            return {
                "ok": False,
                "provider": provider_name,
                "model": temp_client.get_model_for_provider(provider_name),
                "models": [],
                "message": f"API key missing ({preset.get('api_key_env', 'API_KEY')}).",
            }
        models = inst.list_models()
        return {
            "ok": True,
            "provider": provider_name,
            "model": temp_client.get_model_for_provider(provider_name),
            "base_url": temp_client.get_base_url_for_provider(provider_name),
            "models": models[:25],
            "count": len(models),
            "message": f"Connected / resolved {len(models)} model(s) for '{provider_name}'.",
        }


# Backwards compatibility alias: Every skill importing OpenRouterClient continues to work seamlessly!
class OpenRouterClient(UniversalLLMClient):
    """Backwards-compatible alias for UniversalLLMClient."""
    pass


def get_llm_client() -> UniversalLLMClient:
    return UniversalLLMClient()
