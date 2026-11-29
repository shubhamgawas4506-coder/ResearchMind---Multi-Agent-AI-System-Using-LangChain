from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class AgentSpec:
    name: str
    handler: Callable
    dependencies: tuple[str, ...] = ()
    retries: int = 1
    timeout: float = 60.0


class AgentRegistry:

    def __init__(self):
        self.agents: dict[str, AgentSpec] = {}

    def register(self, spec: AgentSpec):
        if spec.name in self.agents:
            raise ValueError(f"Duplicate agent: {spec.name}")

        if spec.retries < 0 or spec.timeout <= 0:
            raise ValueError("Invalid retry or timeout configuration")

        self.agents[spec.name] = spec

    def validate(self):
        visiting = set()
        visited = set()

        def visit(name):
            if name in visiting:
                raise ValueError(f"Circular dependency: {name}")

            if name in visited:
                return

            if name not in self.agents:
                raise ValueError(f"Unknown dependency: {name}")

            visiting.add(name)

            for dependency in self.agents[name].dependencies:
                visit(dependency)

            visiting.remove(name)
            visited.add(name)

        for name in self.agents:
            visit(name)
