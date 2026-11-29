import httpx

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
