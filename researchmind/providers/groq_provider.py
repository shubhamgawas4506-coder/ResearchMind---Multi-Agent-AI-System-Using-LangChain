import os
import asyncio
import random
from pathlib import Path
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from researchmind.providers.token_budget import reserve_generation

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from researchmind.providers.response import TruncatedModelResponse, extract_text, visible_text

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def is_rate_limit(exc):
    return (
        getattr(exc, "status_code", None) == 429
        or type(exc).__name__ == "RateLimitError"
    )


def retry_delay(exc, attempt):

    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", {}) or {}
    value = headers.get("retry-after")

    if value:
        try:
            return max(float(value), 0.0)
        except (ValueError, TypeError):
            try:
                date = parsedate_to_datetime(value)
                if date.tzinfo is None:
                    date = date.replace(tzinfo=timezone.utc)
                return max(
                    (date - datetime.now(timezone.utc)).total_seconds(),
                    0.0
                )
            except (ValueError, TypeError, OverflowError):
                pass

    return min(10 * (2 ** attempt), 30) + random.uniform(0, 1)


class GroqProvider:

    def __init__(self, admission=None, key=None, model=None):

        self.model = model or os.getenv(
            "GROQ_MODEL",
            "openai/gpt-oss-20b"
        )

        selected_key = key if key is not None else os.getenv("GROQ_API_KEY")

        if not selected_key:
            raise RuntimeError("GROQ_API_KEY is missing")

        self.client = ChatGroq(
            api_key=selected_key,
            model=self.model,
            temperature=0,
            timeout=30,
            max_retries=0,
            max_tokens=3000,
            **(
                {"reasoning_effort": "low"}
                if "gpt-oss" in self.model
                else {}
            )
        )

        self.lock = asyncio.Lock()
        self.admission = admission


    async def generate(self, system, prompt):

        async with self.lock:
            reservation = await reserve_generation(
                self.admission,
                "groq",
                [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt}
                ],
                3000
            )

            response = await self.client.ainvoke([
                ("system", system),
                ("human", prompt)
            ])

            await self.record_usage(reservation, response.usage_metadata)
            return extract_text(response)

    async def record_usage(self, reservation, usage):
        if reservation and usage:
            await self.admission.record_tokens(
                reservation, usage.get("input_tokens"), usage.get("output_tokens")
            )

    async def stream(self, messages):
        async with self.lock:
            reservation = await reserve_generation(
                self.admission, "groq", messages, 1536
            )
            async for chunk in self.client.astream(messages, max_tokens=1536):
                await self.record_usage(reservation, chunk.usage_metadata)
                if chunk.response_metadata.get("finish_reason") == "length":
                    raise TruncatedModelResponse("Model output token limit reached")
                text = visible_text(chunk.content)
                if text:
                    yield text
