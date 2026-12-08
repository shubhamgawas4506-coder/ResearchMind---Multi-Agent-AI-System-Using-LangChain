import json

import httpx

from researchmind.providers.token_budget import reserve_generation

from researchmind.providers.response import InvalidModelResponse, TruncatedModelResponse


class OpenRouterProvider:
    """Text streaming through OpenRouter's documented zero-price router."""

    model = "openrouter/free"

    def __init__(self, key, admission=None):
        self.key = key
        self.admission = admission

    async def validate(self):
        async with httpx.AsyncClient(timeout=12, trust_env=False) as client:
            response = await client.get(
                "https://openrouter.ai/api/v1/key",
                headers={"Authorization": "Bearer " + self.key}
            )
            if response.status_code in {401, 403}:
                return False
            response.raise_for_status()
            data = response.json()

            if not isinstance(data, dict):
                raise ValueError("Invalid OpenRouter metadata")

            return isinstance(data.get("data"), dict)

    async def generate(self, system, prompt):
        from contextlib import aclosing

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt}
        ]
        parts = []
        async with aclosing(self.stream(messages)) as response:
            async for text in response:
                parts.append(text)

        answer = "".join(parts).strip()
        if not answer:
            raise InvalidModelResponse("Empty OpenRouter response")
        return answer

    async def stream(self, messages):
        reservation = await reserve_generation(
            self.admission, "openrouter", messages, 1536
        )
        async with httpx.AsyncClient(timeout=35, trust_env=False) as client:
            async with client.stream(
                "POST",
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": "Bearer " + self.key},
                json={
                    "model": self.model,
                    "messages": messages,
                    "stream": True,
                    "max_tokens": 1536,
                    "provider": {
                        "max_price": {"prompt": 0, "completion": 0, "request": 0},
                        "data_collection": "deny",
                        "zdr": True
                    }
                }
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        return
                    try:
                        event = json.loads(payload)
                    except ValueError as exc:
                        raise InvalidModelResponse("Invalid OpenRouter event") from exc
                    if event.get("error"):
                        raise InvalidModelResponse("OpenRouter rejected the generation")

                    if reservation and (usage := event.get("usage")):
                        await self.admission.record_tokens(
                            reservation, usage.get("prompt_tokens"), usage.get("completion_tokens")
                        )

                    for choice in event.get("choices", []):
                        if choice.get("finish_reason") == "length":
                            raise TruncatedModelResponse("Model output token limit reached")
                        text = (choice.get("delta") or {}).get("content")
                        if isinstance(text, str) and text:
                            yield text
        raise InvalidModelResponse("OpenRouter response closed before completion")
