"""Transactional account deletion."""

from pymongo.errors import PyMongoError

from fastapi import HTTPException

from researchmind.auth.passwords import verify_password


def delete_account(store, owner, password):
    db = store.users.database

    row = store.users.find_one({"id": owner})

    if not row or not verify_password(
        password, row["password_hash"]
    ):
        raise HTTPException(
            403, "Incorrect password"
        )

    def transaction(session):
        result = store.users.delete_one(
            {
                "id": owner,
                "password_hash": row["password_hash"]
            },
            session=session
        )

        if result.deleted_count != 1:
            raise HTTPException(
                409, "Account changed. Please retry."
            )

        store.sessions.delete_many(
            {"user_id": owner},
            session=session
        )

        db["research_runs"].delete_many(
            {"owner": owner},
            session=session
        )

        field = "users.user:" + owner

        for collection in (
            "daily_quotas",
            "demo_daily_quotas"
        ):
            db[collection].update_many(
                {field: {"$exists": True}},
                {"$unset": {field: ""}},
                session=session
            )

        return True

    try:
        with db.client.start_session() as session:
            return session.with_transaction(transaction)

    except PyMongoError as exc:
        raise HTTPException(
            503, "Account deletion could not be confirmed"
        ) from exc


def save_owned_research(memory, payload, owner):
    db = memory.collection.database

    def transaction(session):
        result = db["users"].update_one(
            {"id": owner},
            {"$inc": {"research_write_version": 1}},
            session=session
        )

        if result.matched_count != 1:
            raise HTTPException(
                401, "Account no longer exists"
            )

        from datetime import datetime, timezone

        memory.collection.update_one(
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
            upsert=True,
            session=session
        )

    try:
        with db.client.start_session() as session:
            session.with_transaction(transaction)

    except PyMongoError as exc:
        raise HTTPException(
            503, "Research storage unavailable"
        ) from exc
