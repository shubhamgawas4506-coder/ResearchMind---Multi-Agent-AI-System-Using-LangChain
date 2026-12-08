import httpx
import json

from researchmind.providers.response import InvalidModelResponse


class OllamaProvider:

    def __init__(self, model="qwen2.5:3b"):

        self.model = model
        self.base_url = "http://127.0.0.1:11434"

    async def generate(self, system, prompt):

        try:

            async with httpx.AsyncClient(
                timeout=120,
                trust_env=False
            ) as client:

                response = await client.post(
                    self.base_url + "/api/chat",
                    json={
                        "model": self.model,
                        "stream": False,
                        "messages": [
                            {
                                "role": "system",
                                "content": system
                            },
                            {
                                "role": "user",
                                "content": prompt
                            }
                        ],
                        "options": {
                            "temperature": 0,
                            "num_predict": 1800
                        }
                    }
                )

                response.raise_for_status()

        except httpx.RequestError as exc:

            raise ConnectionError(
                "Local Ollama unavailable"
            ) from exc

        data = response.json()

        if data.get("done_reason") == "length":
            raise InvalidModelResponse(
                "Local model response truncated"
            )

        content = data.get("message", {}).get("content")

        if not isinstance(content, str) or not content.strip():
            raise InvalidModelResponse(
                "Local model returned no text"
            )

        return content.strip()

    async def stream(self, messages):
        async with httpx.AsyncClient(timeout=90, trust_env=False) as client:
            async with client.stream(
                "POST",
                self.base_url + "/api/chat",
                json={
                    "model": self.model,
                    "stream": True,
                    "messages": messages,
                    "options": {"num_predict": 1536, "num_ctx": 8192}
                }
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    try:
                        event = json.loads(line)
                    except ValueError as exc:
                        raise InvalidModelResponse("Invalid Ollama event") from exc
                    if event.get("error") or event.get("done_reason") == "length":
                        raise InvalidModelResponse("Local model response incomplete")
                    text = event.get("message", {}).get("content")
                    if isinstance(text, str) and text:
                        yield text
                    if event.get("done"):
                        return
        raise InvalidModelResponse("Local model response closed before completion")
