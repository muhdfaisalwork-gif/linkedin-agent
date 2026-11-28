import os
import time
import requests
from typing import List, Dict, Any, Optional
from .base import BaseLLMProvider


class CustomOpenAICompatibleProvider(BaseLLMProvider):
    """
    Universal OpenAI-Compatible Provider:
    Connects to any endpoint implementing /v1/chat/completions (Groq, DeepSeek, xAI, Mistral,
    Together, Fireworks, Cerebras, NVIDIA NIM, Perplexity, SambaNova, HuggingFace Router,
    Venice, OmniRoute, FreeLLMAPI, LM Studio, vLLM, LiteLLM, or custom servers).
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        provider_id: str = "custom",
        extra_headers: Optional[Dict[str, str]] = None,
        timeout: int = 60,
    ):
        self._provider_id = (provider_id or "custom").strip().lower()
        self._base_url = (base_url or os.getenv("CUSTOM_BASE_URL", "http://localhost:1234/v1")).rstrip("/")
        self._api_key = api_key if api_key is not None else os.getenv("CUSTOM_API_KEY", "")
        self._model = model or os.getenv("CUSTOM_MODEL", "local-model")
        self._extra_headers = dict(extra_headers or {})
        self._timeout = timeout

    @property
    def name(self) -> str:
        return self._provider_id

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def api_key(self) -> str:
        return self._api_key

    @property
    def model(self) -> str:
        return self._model

    def _build_headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        headers.update(self._extra_headers)
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def list_models(self) -> List[str]:
        try:
            headers = {}
            headers.update(self._extra_headers)
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            res = requests.get(f"{self.base_url}/models", headers=headers, timeout=5)
            if res.status_code == 200:
                data = res.json()
                models = [m["id"] for m in data.get("data", []) if isinstance(m, dict) and "id" in m]
                if models:
                    return models
        except Exception:
            pass
        return [self.model]

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2048,
        response_format: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        headers = self._build_headers()

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format

        last_err: Optional[str] = None
        for attempt in range(2):
            try:
                res = requests.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=self._timeout,
                )
                if res.status_code == 200:
                    data = res.json()
                    choices = data.get("choices", [])
                    if not choices:
                        raise RuntimeError(f"Custom LLM endpoint returned no choices: {data}")
                    choice_obj = choices[0] if isinstance(choices[0], dict) else {}
                    msg = choice_obj.get("message", {}) if isinstance(choice_obj.get("message"), dict) else {}
                    content = (
                        msg.get("content")
                        or msg.get("reasoning")
                        or msg.get("reasoning_content")
                        or choice_obj.get("text")
                        or ""
                    )
                    return {
                        "content": content,
                        "model_used": self.model,
                        "provider": self._provider_id,
                        "raw": data,
                    }
                elif res.status_code in (429, 502, 503) and attempt == 0:
                    if "daily" in res.text.lower() or "limit exceeded" in res.text.lower():
                        raise RuntimeError(f"{self._provider_id} quota exceeded HTTP {res.status_code}: {res.text[:200]}")
                    time.sleep(0.5)
                    continue
                else:
                    raise RuntimeError(f"{self._provider_id} endpoint returned HTTP {res.status_code}: {res.text[:200]}")
            except RuntimeError:
                raise
            except Exception as e:
                last_err = str(e)
                if attempt == 0:
                    time.sleep(0.3)
                    continue
                raise RuntimeError(f"{self._provider_id} LLM endpoint error: {last_err}")

        raise RuntimeError(f"{self._provider_id} LLM endpoint error: {last_err or 'Unknown error'}")
