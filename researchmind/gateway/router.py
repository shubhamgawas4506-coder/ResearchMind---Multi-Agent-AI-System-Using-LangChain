import asyncio
import time

import httpx

from researchmind.providers.response import InvalidModelResponse
from researchmind.providers.groq_provider import is_rate_limit


class GatewayUnavailable(RuntimeError):
    pass


class ModelGateway:

    def __init__(
        self,
        providers,
        primary="groq",
        routes=None,
        max_attempts=10,
        timeout=120
    ):

        if primary not in providers:
            raise ValueError("Primary provider is missing")

        if max_attempts < 1 or timeout <= 0:
            raise ValueError("Invalid gateway configuration")

        self.providers = providers
        self.primary = primary
        self.routes = routes or {}
        self.max_attempts = max_attempts
        self.timeout = timeout
        self.attempts = 0
        self.metrics = []
        self.lock = asyncio.Lock()

    def classify_task(self, system):

        system = system.lower()

        for keyword, task in [
            ("research planner", "planning"),
            ("research writer", "writing"),
            ("research reviewer", "review"),
            ("report editor", "revision")
        ]:

            if keyword in system:
                return task

        return "general"

    def candidates(self, task):

        preferred = self.routes.get(task, self.primary)

        return list(dict.fromkeys([
            preferred,
            self.primary,
            *self.providers.keys()
        ]))

    async def generate(self, system, prompt):

        task = self.classify_task(system)

        for name in self.candidates(task):

            if name not in self.providers:
                continue

            async with self.lock:

                if self.attempts >= self.max_attempts:
                    raise GatewayUnavailable(
                        "Gateway attempt budget exhausted"
                    )

                self.attempts += 1

            started = time.monotonic()

            try:

                response = await asyncio.wait_for(
                    self.providers[name].generate(
                        system, prompt
                    ),
                    timeout=self.timeout
                )

                if not isinstance(response, str) or not response.strip():
                    raise InvalidModelResponse(
                        "Empty provider response"
                    )

                self.metrics.append({
                    "provider": name,
                    "task": task,
                    "status": "completed",
                    "duration": round(
                        time.monotonic() - started, 3
                    )
                })

                return response

            except Exception as exc:

                self.metrics.append({
                    "provider": name,
                    "task": task,
                    "status": "failed",
                    "error": type(exc).__name__,
                    "duration": round(
                        time.monotonic() - started, 3
                    )
                })

                recoverable = (
                    is_rate_limit(exc)
                    or isinstance(exc, (
                        InvalidModelResponse,
                        TimeoutError,
                        ConnectionError,
                        httpx.TransportError
                    ))
                    or getattr(
                        exc,
                        "status_code",
                        getattr(
                            getattr(exc, "response", None),
                            "status_code",
                            None
                        )
                    ) in {429, 500, 502, 503, 504}
                )

                if not recoverable:
                    raise

        raise GatewayUnavailable(
            "All eligible model providers failed"
        )

    def statistics(self):

        return {
            "attempts": self.attempts,
            "remaining": max(
                self.max_attempts - self.attempts, 0
            ),
            "successful": sum(
                item["status"] == "completed"
                for item in self.metrics
            ),
            "failed": sum(
                item["status"] == "failed"
                for item in self.metrics
            ),
            "requests": list(self.metrics)
        }
