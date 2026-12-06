"""Persistent rate limiting for public deployments."""

import hashlib
import time

from datetime import datetime, timezone
from pymongo.errors import DuplicateKeyError


class MongoRateLimiter:

    def __init__(self, collection, namespace, limit=5, window=60):
        if min(limit, window) <= 0:
            raise ValueError("Invalid rate limit")

        self.collection = collection
        self.namespace = namespace
        self.limit = limit
        self.window = window

        collection.create_index(
            "expires_at",
            expireAfterSeconds=0
        )

    def allow(self, key):
        now = time.time()
        bucket = int(now // self.window)

        digest = hashlib.sha256(
            str(key).encode("utf-8")
        ).hexdigest()

        identifier = f"{self.namespace}:{bucket}:{digest}"

        expires = datetime.fromtimestamp(
            (bucket + 2) * self.window,
            tz=timezone.utc
        )

        try:
            self.collection.update_one(
                {"_id": identifier},
                {"$setOnInsert": {
                    "count": 0,
                    "expires_at": expires
                }},
                upsert=True
            )
        except DuplicateKeyError:
            pass

        result = self.collection.update_one(
            {
                "_id": identifier,
                "count": {"$lt": self.limit}
            },
            {"$inc": {"count": 1}}
        )

        return result.modified_count == 1

    def cleanup(self):
        # Expired records are removed by MongoDB TTL.
        pass
