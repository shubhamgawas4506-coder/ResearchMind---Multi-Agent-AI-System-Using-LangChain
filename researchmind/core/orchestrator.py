import asyncio
import inspect
import time

from .models import AgentStatus, AgentResult, ResearchState
from .registry import AgentRegistry, AgentSpec


class ResearchOrchestrator:

    def __init__(
        self,
        registry: AgentRegistry,
        max_concurrency: int = 3
    ):
        if max_concurrency < 1:
            raise ValueError("Concurrency must be positive")

        registry.validate()
        self.registry = registry
        self.max_concurrency = max_concurrency

    async def _execute(
        self,
        spec: AgentSpec,
        state: ResearchState,
        semaphore: asyncio.Semaphore
    ):
        async with semaphore:
            started = time.perf_counter()

            state.results[spec.name] = AgentResult(
                agent=spec.name,
                status=AgentStatus.RUNNING
            )

            state.emit("agent_started", spec.name)

            error = None

            for attempt in range(1, spec.retries + 2):
                try:
                    if not inspect.iscoroutinefunction(spec.handler):
                        raise TypeError("Agent handlers must be async")

                    output = await asyncio.wait_for(
                        spec.handler(state),
                        timeout=spec.timeout
                    )

                    result = AgentResult(
                        agent=spec.name,
                        status=AgentStatus.COMPLETED,
                        output=output,
                        duration=time.perf_counter() - started,
                        attempts=attempt
                    )

                    state.results[spec.name] = result

                    state.emit(
                        "agent_completed",
                        spec.name,
                        duration=result.duration,
                        attempts=attempt
                    )

                    return

                except Exception as exc:
                    error = type(exc).__name__

                    state.emit(
                        "agent_attempt_failed",
                        spec.name,
                        attempt=attempt,
                        error=error
                    )

                    if attempt <= spec.retries:
                        await asyncio.sleep(min(2 ** (attempt - 1), 5))

            state.results[spec.name] = AgentResult(
                agent=spec.name,
                status=AgentStatus.FAILED,
                error=error,
                duration=time.perf_counter() - started,
                attempts=spec.retries + 1
            )

            state.emit("agent_failed", spec.name, error=error)

    async def run(self, topic: str) -> ResearchState:

        if not topic.strip():
            raise ValueError("Research topic cannot be empty")

        state = ResearchState(topic=topic.strip())
        semaphore = asyncio.Semaphore(self.max_concurrency)

        pending = dict(self.registry.agents)

        state.emit("research_started", "supervisor")

        while pending:

            ready = []
            skipped = False

            for name, spec in list(pending.items()):

                dependencies = [
                    state.results.get(dep)
                    for dep in spec.dependencies
                ]

                if any(
                    result and result.status in (
                        AgentStatus.FAILED,
                        AgentStatus.SKIPPED
                    )
                    for result in dependencies
                ):
                    state.results[name] = AgentResult(
                        agent=name,
                        status=AgentStatus.SKIPPED,
                        error="Dependency failed"
                    )

                    state.emit("agent_skipped", name)
                    del pending[name]
                    skipped = True
                    continue

                if all(
                    result and result.status == AgentStatus.COMPLETED
                    for result in dependencies
                ):
                    ready.append(spec)
                    del pending[name]

            if ready:
                await asyncio.gather(*[
                    self._execute(spec, state, semaphore)
                    for spec in ready
                ])
            elif pending and not skipped:
                raise RuntimeError("Workflow cannot progress")

        state.emit("research_finished", "supervisor")

        return state
