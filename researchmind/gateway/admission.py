"""Persistent admission limits for shared provider accounts."""

import asyncio
import os
from datetime import datetime, timedelta, timezone

from pymongo.errors import DuplicateKeyError

from researchmind.providers.response import InvalidModelResponse


GROQ_FREE_MODEL = "openai/gpt-oss-20b"
WINDOWS = {
    "gemini": ("day", "RESEARCH_GEMINI_DAILY_CALLS", 10, 50),
    "groq": ("day", "RESEARCH_GROQ_DAILY_CALLS", 100, 1000),
    "openrouter": ("day", "RESEARCH_OPENROUTER_DAILY_CALLS", 40, 50),
    "tavily": ("month", "RESEARCH_TAVILY_MONTHLY_CREDITS", 800, 1000)
}


TOKEN_LIMITS = {
    "groq": 100_000,
    "gemini": 50_000,
    "openrouter": 50_000
}


class ProviderBudgetExhausted(InvalidModelResponse):
    """The shared provider's configured budget has been reached."""


class ProviderAdmission:
    def __init__(self, collection):
        self.collection = collection
        self.limits = {}
        for name, (_, setting, default, maximum) in WINDOWS.items():
            limit = int(os.getenv(setting, str(default)))
            if not 1 <= limit <= maximum:
                raise RuntimeError(f"Invalid {setting}")
            self.limits[name] = limit
        self.token_limits = {}

        if os.getenv("RESEARCH_TOKEN_BUDGET_ENABLED", "0") == "1":
            for name, default in TOKEN_LIMITS.items():
                setting = "RESEARCH_" + name.upper() + "_DAILY_TOKENS"
                limit = int(os.getenv(setting, str(default)))

                if not 1 <= limit <= 10_000_000:
                    raise RuntimeError(f"Invalid {setting}")

                self.token_limits[name] = limit

        collection.create_index("expires_at", expireAfterSeconds=0)

    def reserve(self, provider, estimated_tokens=None):
        token_limit = self.token_limits.get(provider)

        if token_limit is not None:
            if (
                type(estimated_tokens) is not int
                or estimated_tokens <= 0
            ):
                raise ProviderBudgetExhausted(
                    "Token reservation required"
                )

            if estimated_tokens > token_limit:
                raise ProviderBudgetExhausted(
                    "Request exceeds shared token budget"
                )

        now = datetime.now(timezone.utc)
        window = WINDOWS[provider][0]
        period = now.strftime("%Y-%m" if window == "month" else "%Y-%m-%d")
        key = f"{provider}:{period}"
        try:
            self.collection.update_one(
                {"_id": key},
                {"$setOnInsert": {
                    "provider": provider,
                    "period": period,
                    "attempts": 0,
                    "reserved_tokens": 0,
                    "accounted_attempts": 0,
                    "unaccounted_attempts": 0,
                    "reported_total_tokens": 0,
                    "expires_at": now + timedelta(days=62)
                }},
                upsert=True
            )
        except DuplicateKeyError:
            pass

        query = {
            "_id": key,
            "attempts": {"$lt": self.limits[provider]}
        }

        increments = {"attempts": 1}

        if token_limit is not None:
            remaining = token_limit - estimated_tokens

            # Never assume earlier unaccounted requests were free.
            # Legacy documents without these counters fail closed.
            query["unaccounted_attempts"] = 0

            query["reserved_tokens"] = {
                "$gte": 0,
                "$lte": remaining
            }

            query["reported_total_tokens"] = {
                "$gte": 0,
                "$lte": remaining
            }

            query["accounted_attempts"] = {"$gte": 0}

            query["$expr"] = {
                "$eq": [
                    {"$ifNull": ["$attempts", -1]},
                    {"$ifNull": ["$accounted_attempts", -2]}
                ]
            }

            increments["reserved_tokens"] = estimated_tokens
            increments["accounted_attempts"] = 1

        elif provider in TOKEN_LIMITS:
            # Record calls made while token accounting is disabled.
            # A later configuration change cannot erase this history.
            increments["unaccounted_attempts"] = 1

        reservation = self.collection.update_one(
            query,
            {"$inc": increments}
        )
        if reservation.modified_count != 1:
            raise ProviderBudgetExhausted("Shared provider budget exhausted")
        return key

    async def admit(self, provider):
        return await asyncio.to_thread(self.reserve, provider)

    async def admit_tokens(self, provider, estimated_tokens):
        return await asyncio.to_thread(
            self.reserve, provider, estimated_tokens
        )

    async def record_tokens(self, key, input_tokens, output_tokens):
        if not all(
            type(count) is int and 0 <= count <= 1_000_000
            for count in (input_tokens, output_tokens)
        ):
            return
        await asyncio.to_thread(
            self.collection.update_one,
            {"_id": key},
            {"$inc": {
                "reported_input_tokens": input_tokens,
                "reported_output_tokens": output_tokens,
                "reported_total_tokens": input_tokens + output_tokens
            }}
        )
