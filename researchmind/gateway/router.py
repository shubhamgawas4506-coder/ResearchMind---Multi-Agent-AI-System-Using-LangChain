import asyncio
import time

from researchmind.gateway.policy import (
    ordered_candidates,
    recoverable_failure,
    task_routes
)

from researchmind.providers.response import InvalidModelResponse
from researchmind.gateway.health import ProviderHealth


class GatewayUnavailable(RuntimeError):
    pass


class ModelGateway:

    def __init__(
        self,
        providers,
        primary="groq",
        routes=None,
        max_attempts=10,
        timeout=120,
        health=None
    ):

        if primary not in providers:
            raise ValueError("Primary provider is missing")

        if max_attempts < 1 or timeout <= 0:
            raise ValueError("Invalid gateway configuration")

        self.providers = providers
        self.primary = primary
        self.routes = task_routes(
            providers, primary, routes
        )
        self.max_attempts = max_attempts
        self.timeout = timeout
        self.attempts = 0
        self.metrics = []
        self.lock = asyncio.Lock()
        self.health = health if health is not None else ProviderHealth()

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

        return ordered_candidates(
            self.providers,
            preferred=preferred,
            primary=self.primary
        )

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

                lease = self.health.acquire(name)
                if lease is None:
                    continue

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
                    "preferred_provider": self.routes.get(
                        task, self.primary
                    ),
                    "status": "completed",
                    "duration": round(
                        time.monotonic() - started, 3
                    )
                })

                self.health.success(lease)
                return response

            except Exception as exc:

                self.metrics.append({
                    "provider": name,
                    "task": task,
                    "preferred_provider": self.routes.get(
                        task, self.primary
                    ),
                    "status": "failed",
                    "error": type(exc).__name__,
                    "duration": round(
                        time.monotonic() - started, 3
                    )
                })

                self.health.failure(lease, exc)
                recoverable = recoverable_failure(exc)

                if not recoverable:
                    raise
            finally:
                self.health.release(lease)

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
