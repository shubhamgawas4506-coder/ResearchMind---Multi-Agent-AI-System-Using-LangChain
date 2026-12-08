import asyncio
import os
import time
from contextlib import aclosing


from researchmind.gateway.admission import GROQ_FREE_MODEL, ProviderBudgetExhausted
from researchmind.gateway.router import GatewayUnavailable
from researchmind.gateway.health import (
    ProviderHealth,
    SHARED_PROVIDER_HEALTH
)
from researchmind.gateway.policy import (
    ordered_candidates,
    classify_failure,
    recoverable_failure
)
from researchmind.providers.groq_provider import GroqProvider, retry_delay
from researchmind.providers.ollama_provider import OllamaProvider
from researchmind.providers.openrouter import OpenRouterProvider
from researchmind.providers.gemini import create_gemini_provider
from researchmind.providers.response import InvalidModelResponse


class ChatGateway:
    def __init__(self, providers, health=None):
        self.providers = providers
        self.health = health if health is not None else ProviderHealth()
        self.cooldown_until = {}

    async def stream(self, model, messages):
        candidates = ordered_candidates(
            self.providers,
            preferred=None if model == "auto" else model,
            allow_fallback=model == "auto"
        )
        last_error = None
        for name in candidates:
            if name not in self.providers:
                continue

            if self.cooldown_until.get(name, 0) > time.monotonic():
                continue

            lease = self.health.acquire(name)
            if lease is None:
                continue

            emitted = False
            try:
                async with asyncio.timeout(100):
                    async with aclosing(self.providers[name].stream(messages)) as response:
                        async for text in response:
                            emitted = True
                            yield name, text
                if emitted:
                    self.health.success(lease)
                    return
                raise InvalidModelResponse("Provider returned an empty answer")
            except Exception as exc:
                self.health.failure(lease, exc)

                if not recoverable_failure(
                    exc, allow_configuration=True
                ):
                    raise

                last_error = exc
            finally:
                self.health.release(lease)
            if emitted:
                raise GatewayUnavailable("The response was interrupted") from last_error
        raise GatewayUnavailable("No eligible model is available. Try again later.") from last_error


def create_chat_gateway(public, admission):
    providers = {}
    free_keys = not public or os.getenv("RESEARCH_SHARED_FREE_KEYS_CONFIRMED") == "1"
    if os.getenv("RESEARCH_CHAT_ENABLED") != "1":
        return ChatGateway(providers)

    if not public:
        providers["ollama"] = OllamaProvider(model=os.getenv("OLLAMA_MODEL", "qwen2.5:3b"))

    if (
        free_keys and os.getenv("GROQ_API_KEY")
        and (not public or os.getenv("GROQ_MODEL", GROQ_FREE_MODEL) == GROQ_FREE_MODEL)
    ):
        providers["groq"] = GroqProvider(admission=admission)

    gemini = create_gemini_provider(admission)
    if free_keys and gemini is not None:
        providers["gemini"] = gemini

    key = os.getenv("OPENROUTER_API_KEY")
    if free_keys and key and os.getenv("RESEARCH_OPENROUTER_ENABLED") == "1":
        providers["openrouter"] = OpenRouterProvider(key, admission)

    return ChatGateway(providers, health=SHARED_PROVIDER_HEALTH)
