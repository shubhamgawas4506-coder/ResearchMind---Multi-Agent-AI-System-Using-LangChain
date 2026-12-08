"""Process-local circuit breakers for eligible model providers."""

import time
from dataclasses import dataclass
from threading import RLock

from researchmind.gateway.policy import classify_failure
from researchmind.providers.groq_provider import retry_delay


@dataclass
class ProviderState:
    failures: int = 0
    until: float = 0.0
    probing: bool = False
    opened: bool = False
    last_failure: str = ""


class ProviderHealth:
    def __init__(self, clock=None):
        self.clock = clock or time.monotonic
        self.states = {}
        self.lock = RLock()

    def acquire(self, name):
        with self.lock:
            state = self.states.setdefault(name, ProviderState())

            if state.until > self.clock():
                return False

            if state.opened:
                if state.probing:
                    return False
                state.probing = True

            return True

    def success(self, name):
        with self.lock:
            self.states[name] = ProviderState()

    def release(self, name):
        with self.lock:
            state = self.states.get(name)
            if state:
                state.probing = False

    def failure(self, name, exc):
        kind = classify_failure(exc)

        with self.lock:
            state = self.states.setdefault(name, ProviderState())
            was_probe = state.probing
            state.probing = False

            if kind == "unexpected":
                return

            state.failures += 1
            state.last_failure = kind

            delay = 0

            if kind == "rate_limit":
                delay = max(1, min(retry_delay(exc, 0), 300))
            elif kind in {"budget", "configuration"}:
                delay = 60
            elif state.failures >= 2 or was_probe:
                delay = min(
                    15 * (2 ** min(state.failures - 2, 4)),
                    240
                )
                delay = max(15, delay)

            if delay:
                state.opened = True
                state.until = max(
                    state.until,
                    self.clock() + delay
                )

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
                    "probe_active": state.probing
                }
                for name, state in self.states.items()
            }


SHARED_PROVIDER_HEALTH = ProviderHealth()
