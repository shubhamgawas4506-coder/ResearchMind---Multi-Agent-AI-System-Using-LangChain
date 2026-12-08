"""Bounded Gemini text generation with shared admission control."""

import os
import httpx

from researchmind.providers.token_budget import reserve_generation

from researchmind.providers.response import (
    InvalidModelResponse,
    TruncatedModelResponse
)


class GeminiProvider:
    model = "gemini-3.1-flash-lite"

    def __init__(self, key, admission=None):
        if not key:
            raise ValueError("Gemini API key is missing")
        self.key = key
        self.admission = admission

    @staticmethod
    def payload(messages, max_tokens):
        instructions = []
        contents = []

        for message in messages:
            role = message["role"]
            text = message["content"]

            if role == "system":
                instructions.append({"text": text})
                continue

            if role not in {"user", "assistant"}:
                raise ValueError("Unsupported message role")

            contents.append({
                "role": "model" if role == "assistant" else "user",
                "parts": [{"text": text}]
            })

        if not contents:
            raise ValueError("Gemini requires conversation content")

        result = {
            "contents": contents,
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "temperature": 0.2,
                "candidateCount": 1
            }
        }

        if instructions:
            result["systemInstruction"] = {
                "parts": instructions
            }

        return result

    @staticmethod
    def extract(data):
        candidates = data.get("candidates") or []

        if not candidates:
            raise InvalidModelResponse("Gemini returned no candidate")

        candidate = candidates[0]
        reason = candidate.get("finishReason")

        if reason == "MAX_TOKENS":
            raise TruncatedModelResponse("Gemini output limit reached")

        if reason != "STOP":
            raise InvalidModelResponse("Gemini generation incomplete")

        parts = candidate.get("content", {}).get("parts", [])

        text = "".join(
            part["text"]
            for part in parts
            if isinstance(part.get("text"), str)
            and not part.get("thought", False)
        ).strip()

        if not text:
            raise InvalidModelResponse("Gemini returned no visible text")

        return text

    async def complete(self, messages, max_tokens):
        payload = self.payload(messages, max_tokens)

        reservation = await reserve_generation(
            self.admission, "gemini", messages, max_tokens
        )

        endpoint = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + self.model + ":generateContent"
        )

        async with httpx.AsyncClient(
            timeout=45,
            trust_env=False
        ) as client:
            response = await client.post(
                endpoint,
                headers={"x-goog-api-key": self.key},
                json=payload
            )
            response.raise_for_status()

            try:
                data = response.json()
            except ValueError as exc:
                raise InvalidModelResponse(
                    "Invalid Gemini response"
                ) from exc

        usage = data.get("usageMetadata") or {}

        if reservation:
            output = usage.get("candidatesTokenCount", 0)
            thoughts = usage.get("thoughtsTokenCount", 0)

            if type(output) is int and type(thoughts) is int:
                await self.admission.record_tokens(
                    reservation,
                    usage.get("promptTokenCount"),
                    output + thoughts
                )

        return self.extract(data)

    async def generate(self, system, prompt):
        return await self.complete([
            {"role": "system", "content": system},
            {"role": "user", "content": prompt}
        ], max_tokens=3000)

    async def stream(self, messages):
        # Buffered adapter: genuine token streaming is a later upgrade.
        answer = await self.complete(messages, max_tokens=1536)
        yield answer


def create_gemini_provider(admission=None):
    if os.getenv("RESEARCH_GEMINI_ENABLED") != "1":
        return None

    if os.getenv("RESEARCH_GEMINI_FREE_CONFIRMED") != "1":
        return None

    if os.getenv("RESEARCH_GEMINI_DATA_POLICY_CONFIRMED") != "1":
        return None

    if (
        admission is not None
        and os.getenv("RESEARCH_SHARED_FREE_KEYS_CONFIRMED") != "1"
    ):
        return None

    key = os.getenv("GEMINI_API_KEY")

    if not key:
        return None

    return GeminiProvider(key, admission)
