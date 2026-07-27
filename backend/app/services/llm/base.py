from abc import ABC, abstractmethod
from typing import Any


class LLMProvider(ABC):
    """
    Абстракция над LLM-провайдерами.
    Бизнес-логика должна зависеть только от этого интерфейса.
    """

    @abstractmethod
    async def generate_text(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
    ) -> str:
        """Сгенерировать обычный текст."""
        ...

    @abstractmethod
    async def generate_json(
        self,
        prompt: str,
        schema: dict[str, Any],
        *,
        system_prompt: str | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """
        Сгенерировать JSON по схеме.
        schema — JSON Schema (dict), которую модель должна соблюсти.
        """
        ...