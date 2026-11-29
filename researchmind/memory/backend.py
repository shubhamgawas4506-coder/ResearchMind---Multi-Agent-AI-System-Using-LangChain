import os

from pathlib import Path

from researchmind.auth.store import AuthStore
from researchmind.memory.sqlite_store import ResearchMemory


def create_storage(db_path=None, mongo_client=None):

    backend = os.getenv(
        "RESEARCH_MEMORY_BACKEND", "sqlite"
    ).lower()

    # Explicit test databases always remain isolated.

    if db_path is not None or backend == "sqlite":

        path = Path(
            db_path or os.getenv(
                "RESEARCH_DB_PATH",
                "data/researchmind.db"
            )
        )

        return ResearchMemory(path), AuthStore(path)

    if backend != "mongodb":
        raise ValueError("Unknown storage backend")

    from pymongo import MongoClient

    from researchmind.auth.mongo_store import MongoAuthStore
    from researchmind.memory.mongo_store import MongoResearchMemory

    database = os.getenv(
        "MONGODB_DATABASE", "researchmind"
    )

    if mongo_client is None:

        uri = os.getenv("MONGODB_URI")

        if not uri:
            raise RuntimeError("MongoDB URI required")

        mongo_client = MongoClient(
            uri,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
            socketTimeoutMS=10000
        )

        mongo_client.admin.command("ping")

    memory = MongoResearchMemory(
        client=mongo_client,
        database=database
    )

    auth = MongoAuthStore(
        mongo_client,
        database=database
    )

    return memory, auth
