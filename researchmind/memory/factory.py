import os

from researchmind.memory.sqlite_store import ResearchMemory


def create_memory():

    backend = os.getenv(
        "RESEARCH_MEMORY_BACKEND", "sqlite"
    ).lower()

    if backend == "sqlite":

        return ResearchMemory(
            os.getenv(
                "RESEARCH_DB_PATH",
                "data/researchmind.db"
            )
        )

    if backend == "mongodb":

        from researchmind.memory.mongo_store import (
            MongoResearchMemory
        )

        return MongoResearchMemory(
            uri=os.getenv("MONGODB_URI"),
            database=os.getenv(
                "MONGODB_DATABASE", "researchmind"
            )
        )

    raise ValueError("Unknown memory backend")
