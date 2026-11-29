import time

from collections import OrderedDict, deque
from threading import Lock


class RateLimiter:

    def __init__(
        self,
        limit=5,
        window=60,
        max_keys=10000
    ):

        if min(limit, window, max_keys) <= 0:
            raise ValueError("Invalid rate limit")

        self.limit = limit
        self.window = window
        self.max_keys = max_keys
        self.entries = OrderedDict()
        self.lock = Lock()

    def allow(self, key):

        now = time.monotonic()

        with self.lock:

            if key not in self.entries:

                if len(self.entries) >= self.max_keys:
                    return False

                self.entries[key] = deque()

            events = self.entries[key]

            while events and events[0] <= now - self.window:
                events.popleft()

            if len(events) >= self.limit:
                return False

            events.append(now)

            return True

    def cleanup(self):

        now = time.monotonic()

        with self.lock:

            for key, events in list(self.entries.items()):

                while events and events[0] <= now - self.window:
                    events.popleft()

                if not events:
                    del self.entries[key]
