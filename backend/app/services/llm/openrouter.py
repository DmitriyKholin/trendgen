import json
import os
from typing import Any

import httpx

from app.services.llm.base import LLMProvider
from dotenv import load_dotenv

load_dotenv()

class OpenRouterProvider(LLMProvider):
    """
    LLM через OpenRouter API.
    Документация: https://openrouter.ai/docs
    """

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str = "https://openrouter.ai/api/v1",
        timeout: float = 90.0,
    ):
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY", "")
        self.model = model or os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

        if not self.api_key:
            raise ValueError("OPENROUTER_API_KEY не задан. Добавь его в .env")

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": os.getenv("OPENROUTER_SITE_URL", "https://trendgen.pro"),
            "X-Title": os.getenv("OPENROUTER_APP_NAME", "TrendGen"),
        }

    async def _chat(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float,
        max_tokens: int | None,
        response_format: dict[str, Any] | None = None,
        model: str | None = None,
    ) -> str:
        target_model = model or self.model
        
        payload: dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if response_format is not None:
            payload["response_format"] = response_format

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            )

            if resp.status_code >= 400:
                raise RuntimeError(f"OpenRouter error {resp.status_code}: {resp.text}")

            data = resp.json()
            try:
                return data["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as e:
                raise RuntimeError(f"Некорректный ответ OpenRouter: {data}") from e

    def _build_messages(
        self,
        prompt: str,
        system_prompt: str | None,
        images_base64: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
            
        if images_base64:
            content_array = [{"type": "text", "text": prompt}]
            for img_b64 in images_base64:
                content_array.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}
                })
            messages.append({"role": "user", "content": content_array})
        else:
            messages.append({"role": "user", "content": prompt})
            
        return messages

    async def generate_text(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        images_base64: list[str] | None = None,
        model: str | None = None,
    ) -> str:
        content = await self._chat(
            self._build_messages(prompt, system_prompt, images_base64),
            temperature=temperature,
            max_tokens=max_tokens,
            model=model,
        )
        return content.strip()

    async def generate_json(
        self,
        prompt: str,
        schema: dict[str, Any],
        *,
        system_prompt: str | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        schema_str = json.dumps(schema, ensure_ascii=False, indent=2)
        enforced_system = (
            (system_prompt + "\n\n") if system_prompt else ""
        ) + (
            "Ты возвращаешь ТОЛЬКО валидный JSON без markdown и пояснений.\n"
            f"JSON должен соответствовать этой схеме:\n{schema_str}"
        )

        raw = await self._chat(
            self._build_messages(prompt, enforced_system),
            temperature=temperature,
            max_tokens=max_tokens,
            model=model,
        )

        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"Модель вернула не-JSON:\n{raw}") from e

        if not isinstance(data, dict):
            raise RuntimeError(f"Ожидали JSON-object, получили: {type(data)}")

        return data
