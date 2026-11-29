from datetime import datetime, timezone
import re


class MongoResearchMemory:

    def __init__(
        self,
        uri=None,
        database="researchmind",
        client=None
    ):

        if client is None:

            if not uri:
                raise ValueError("MongoDB URI required")

            from pymongo import MongoClient

            client = MongoClient(
                uri,
                serverSelectionTimeoutMS=5000
            )

        self.client = client
        self.collection = client[database]["research_runs"]

        self.collection.create_index(
            [("owner", 1), ("run_id", 1)],
            unique=True
        )

        self.collection.create_index(
            [("owner", 1), ("created_at", -1)]
        )

    def save(self, payload, owner="local"):

        if not owner or not payload.get("run_id"):
            raise ValueError("Owner and run ID required")

        self.collection.update_one(
            {
                "owner": owner,
                "run_id": payload["run_id"]
            },
            {
                "$set": {
                    "topic": payload.get("topic", ""),
                    "mode": payload.get("mode", "quick"),
                    "status": (
                        "completed"
                        if payload.get("complete")
                        else "partial"
                    ),
                    "payload": payload
                },
                "$setOnInsert": {
                    "created_at": datetime.now(
                        timezone.utc
                    ).isoformat()
                }
            },
            upsert=True
        )

    def get(self, run_id, owner="local"):

        result = self.collection.find_one({
            "owner": owner,
            "run_id": run_id
        })

        return result["payload"] if result else None

    def history(self, owner="local", limit=50):

        return list(
            self.collection.find(
                {"owner": owner},
                {"_id": 0, "payload": 0, "owner": 0}
            ).sort(
                "created_at", -1
            ).limit(
                max(1, min(int(limit), 100))
            )
        )

    def search(self, query, owner="local", limit=20):

        return list(
            self.collection.find(
                {
                    "owner": owner,
                    "topic": {
                        "$regex": re.escape(query),
                        "$options": "i"
                    }
                },
                {"_id": 0, "payload": 0, "owner": 0}
            ).sort(
                "created_at", -1
            ).limit(
                max(1, min(int(limit), 100))
            )
        )

    def delete(self, run_id, owner="local"):

        result = self.collection.delete_one({
            "owner": owner,
            "run_id": run_id
        })

        return result.deleted_count > 0

    def close(self):
        self.client.close()
