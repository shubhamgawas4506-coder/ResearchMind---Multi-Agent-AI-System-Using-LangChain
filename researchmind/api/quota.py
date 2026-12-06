from datetime import datetime, timezone, timedelta

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError


class DailyQuota:

    def __init__(self, collection, global_limit=20, user_limit=3):

        self.collection = collection
        self.global_limit = global_limit
        self.user_limit = user_limit

        collection.create_index(
            "expires_at",
            expireAfterSeconds=0
        )

    def reserve(self, owner):

        if not owner or owner == "local":
            return False

        now = datetime.now(timezone.utc)

        day = now.strftime("%Y-%m-%d")

        expires = (
            now.replace(
                hour=0, minute=0, second=0, microsecond=0
            ) + timedelta(days=2)
        )

        user_key = "user:" + owner

        try:

            self.collection.update_one(
                {"_id": day},
                {
                    "$setOnInsert": {
                        "total": 0,
                        "users": {},
                        "expires_at": expires
                    }
                },
                upsert=True
            )

        except DuplicateKeyError:
            pass

        field = "users." + user_key

        result = self.collection.find_one_and_update(
            {
                "_id": day,
                "total": {"$lt": self.global_limit},
                "$or": [
                    {field: {"$exists": False}},
                    {field: {"$lt": self.user_limit}}
                ]
            },
            {
                "$inc": {
                    "total": 1,
                    field: 1
                }
            },
            return_document=ReturnDocument.AFTER
        )

        return result is not None

    def reserve_existing_account(self, owner):
        if not owner or owner == "local":
            return False

        db = self.collection.database

        now = datetime.now(timezone.utc)
        day = now.strftime("%Y-%m-%d")

        expires = (
            now.replace(
                hour=0, minute=0,
                second=0, microsecond=0
            ) + timedelta(days=2)
        )

        field = "users.user:" + owner

        try:
            self.collection.update_one(
                {"_id": day},
                {"$setOnInsert": {
                    "total": 0,
                    "users": {},
                    "expires_at": expires
                }},
                upsert=True
            )
        except DuplicateKeyError:
            pass

        def transaction(session):
            account = db["users"].update_one(
                {"id": owner},
                {"$inc": {"quota_write_version": 1}},
                session=session
            )

            if account.matched_count != 1:
                return False

            result = self.collection.find_one_and_update(
                {
                    "_id": day,
                    "total": {"$lt": self.global_limit},
                    "$or": [
                        {field: {"$exists": False}},
                        {field: {"$lt": self.user_limit}}
                    ]
                },
                {"$inc": {
                    "total": 1,
                    field: 1
                }},
                return_document=ReturnDocument.AFTER,
                session=session
            )

            return result is not None

        with db.client.start_session() as session:
            return session.with_transaction(transaction)
