import json
import os
import re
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
        timeout: float = 120.0,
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

    # ---------------------------------------------------------------
    # Устойчивый парсинг JSON из ответа модели
    # ---------------------------------------------------------------
    @staticmethod
    def _strip_markdown_fence(text: str) -> str:
        """Убирает обёртку ```json ... ``` (в любом виде)."""
        t = text.strip()
        if t.startswith("```"):
            # срезаем первую строку с ``` (и возможным 'json')
            t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
            # срезаем закрывающие ``` в конце, если есть
            if t.endswith("```"):
                t = t[:-3]
        return t.strip()

    @staticmethod
    def _extract_json_span(text: str) -> str | None:
        """
        Находит первый '{' и парный ему '}' (или конец строки, если обрезано).
        Возвращает подстроку-кандидат JSON-объекта.
        """
        start = text.find("{")
        if start == -1:
            return None

        depth = 0
        in_string = False
        escape = False
        for i in range(start, len(text)):
            ch = text[i]
            if in_string:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[start:i + 1]
        # Не закрылось (обрезано) — вернём всё от старта
        return text[start:]

    @staticmethod
    def _repair_truncated_json(candidate: str) -> str:
        """
        Пытается 'починить' обрезанный JSON:
        - закрывает незакрытую строку,
        - обрезает висящую запятую,
        - добавляет недостающие ] и }.
        """
        s = candidate.strip()

        # Считаем баланс скобок с учётом строк
        in_string = False
        escape = False
        stack: list[str] = []
        for ch in s:
            if in_string:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch in "{[":
                stack.append(ch)
            elif ch == "}":
                if stack and stack[-1] == "{":
                    stack.pop()
            elif ch == "]":
                if stack and stack[-1] == "[":
                    stack.pop()

        # Если оборвались внутри строки — закрываем кавычку
        if in_string:
            s += '"'

        # Убираем висящую запятую в конце (типа: ... "risks": "текст",)
        s = re.sub(r",\s*$", "", s.rstrip())

        # Дозакрываем скобки в обратном порядке
        for opener in reversed(stack):
            s += "}" if opener == "{" else "]"

        return s

    def _parse_json_robust(self, raw: str) -> dict[str, Any]:
        # 1) простой путь
        cleaned = self._strip_markdown_fence(raw)
        try:
            data = json.loads(cleaned)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

        # 2) вырезаем JSON-объект из текста
        candidate = self._extract_json_span(cleaned)
        if candidate:
            try:
                data = json.loads(candidate)
                if isinstance(data, dict):
                    return data
            except json.JSONDecodeError:
                # 3) чиним обрезанный JSON
                repaired = self._repair_truncated_json(candidate)
                try:
                    data = json.loads(repaired)
                    if isinstance(data, dict):
                        return data
                except json.JSONDecodeError:
                    pass

        # Ничего не вышло
        preview = raw[:1500]
        raise RuntimeError(f"Модель вернула не-JSON:\n{preview}")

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
            "Не оборачивай JSON в тройные кавычки. Не добавляй текст до или после JSON.\n"
            f"JSON должен соответствовать этой схеме:\n{schema_str}"
        )

        raw = await self._chat(
            self._build_messages(prompt, enforced_system),
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
            model=model,
        )

        return self._parse_json_robust(raw)
