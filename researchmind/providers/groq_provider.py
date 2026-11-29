import os
import asyncio
import random
from pathlib import Path
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from researchmind.providers.response import extract_text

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

    def __init__(self):

        self.model = os.getenv(
            "GROQ_MODEL",
            "openai/gpt-oss-20b"
        )

        if not os.getenv("GROQ_API_KEY"):
            raise RuntimeError("GROQ_API_KEY is missing")

        self.client = ChatGroq(
            model=self.model,
            temperature=0,
            timeout=30,
            max_retries=0,
            max_tokens=3000,
            model_kwargs=(
                {"reasoning_effort": "low"}
                if "gpt-oss" in self.model
                else {}
            )
        )

        self.lock = asyncio.Lock()


    async def generate(self, system, prompt):

        async with self.lock:

            response = await self.client.ainvoke([
                ("system", system),
                ("human", prompt)
            ])

            metadata = response.response_metadata or {}

            print(
                "[GROQ] Finish reason:",
                metadata.get("finish_reason", "unknown"),
                flush=True
            )

            return extract_text(response)
