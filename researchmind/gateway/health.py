"""Process-local, lease-protected provider circuit breakers."""

import time
from dataclasses import dataclass, field
from threading import RLock

from researchmind.gateway.policy import classify_failure
from researchmind.providers.groq_provider import retry_delay


@dataclass(frozen=True)
class ProviderLease:
    name: str
    generation: int
    identifier: int
    probe: bool = False


@dataclass
class ProviderState:
    failures: int = 0
    until: float = 0.0
    opened: bool = False
    last_failure: str = ""
    generation: int = 0
    probe_id: int | None = None
    active: dict = field(default_factory=dict)


class ProviderHealth:
    def __init__(self, clock=None):
        self.clock = clock or time.monotonic
        self.states = {}
        self.lock = RLock()
        self.sequence = 0

    def acquire(self, name):
        with self.lock:
            state = self.states.setdefault(name, ProviderState())

            if state.until > self.clock():
                return None

            if state.opened and state.probe_id is not None:
                return None

            self.sequence += 1

            lease = ProviderLease(
                name=name,
                generation=state.generation,
                identifier=self.sequence,
                probe=state.opened
            )

            state.active[lease.identifier] = lease

            if lease.probe:
                state.probe_id = lease.identifier

            return lease

    def _consume(self, lease):
        if not isinstance(lease, ProviderLease):
            return None

        state = self.states.get(lease.name)

        if state is None:
            return None

        if state.generation != lease.generation:
            return None

        if state.active.get(lease.identifier) is not lease:
            return None

        state.active.pop(lease.identifier)

        if state.probe_id == lease.identifier:
            state.probe_id = None

        return state

    def _invalidate(self, state):
        state.generation += 1
        state.active.clear()
        state.probe_id = None

    def success(self, lease):
        with self.lock:
            state = self._consume(lease)

            if state is None:
                return False

            if lease.probe:
                self._invalidate(state)
                state.opened = False
                state.until = 0.0

            state.failures = 0
            state.last_failure = ""

            return True

    def release(self, lease):
        with self.lock:
            return self._consume(lease) is not None

    def failure(self, lease, exc):
        kind = classify_failure(exc)

        with self.lock:
            state = self._consume(lease)

            if state is None:
                return False

            if kind == "unexpected":
                return True

            state.failures += 1
            state.last_failure = kind

            delay = 0

            if kind == "rate_limit":
                delay = max(1, min(retry_delay(exc, 0), 300))
            elif kind in {"budget", "configuration"}:
                delay = 60
            elif state.failures >= 2 or lease.probe:
                exponent = max(0, min(state.failures - 2, 4))
                delay = min(15 * (2 ** exponent), 240)

            if delay:
                self._invalidate(state)
                state.opened = True
                state.until = max(
                    state.until,
                    self.clock() + delay
                )

            return True

    def snapshot(self):
        with self.lock:
            now = self.clock()

            return {
                name: {
                    "status": (
                        "open" if state.until > now
                        else "half_open" if state.opened
                        else "closed"
                    ),
                    "failures": state.failures,
                    "retry_after": max(
                        0, round(state.until - now, 2)
                    ),
                    "last_failure": state.last_failure,
                    "probe_active": state.probe_id is not None
                }
                for name, state in self.states.items()
            }


SHARED_PROVIDER_HEALTH = ProviderHealth()
