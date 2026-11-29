from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import uuid4
from researchmind.core.events import publish_event
from datetime import datetime, timezone


class AgentStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class AgentResult:
    agent: str
    status: AgentStatus
    output: Any = None
    error: str | None = None
    duration: float = 0.0
    attempts: int = 0


@dataclass
class ResearchState:
    topic: str
    run_id: str = field(default_factory=lambda: str(uuid4()))
    results: dict[str, AgentResult] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)

    def emit(self, event: str, agent: str, **details):
        self.events.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "agent": agent,
            **details
        })

        publish_event(self.events[-1])

    def output(self, agent: str):
        result = self.results.get(agent)
        if result and result.status == AgentStatus.COMPLETED:
            return result.output
        return None
