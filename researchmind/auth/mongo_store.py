import hmac
import re
import secrets
import time

from datetime import datetime, timezone
from uuid import uuid4

from pymongo.errors import DuplicateKeyError

from researchmind.auth.store import AuthStore
from researchmind.auth.passwords import (
    hash_password,
    verify_password
)


class MongoAuthStore:

    SESSION_TTL = AuthStore.SESSION_TTL

    digest = staticmethod(AuthStore.digest)

    def __init__(self, client, database="researchmind"):

        db = client[database]

        self.users = db["users"]
        self.sessions = db["sessions"]

        self.users.create_index(
            "username", unique=True
        )

        self.users.create_index(
            "id", unique=True
        )

        self.sessions.create_index(
            "token_hash", unique=True
        )

        self.sessions.create_index("user_id")

        self.sessions.create_index(
            "expires_at",
            expireAfterSeconds=0
        )

        self.dummy_password = hash_password(
            secrets.token_hex(24)
        )

    def register(self, username, password):

        username = username.strip().lower()

        if not re.fullmatch(
            r"[a-z0-9_.-]{3,32}", username
        ):
            raise ValueError("Invalid username")

        user = {
            "id": str(uuid4()),
            "username": username
        }

        try:

            self.users.insert_one({
                **user,
                "password_hash": hash_password(password),
                "created_at": int(time.time())
            })

        except DuplicateKeyError:

            raise ValueError(
                "Username unavailable"
            ) from None

        return user


    def register_with_capacity(self, username, password, capacity, invite_hash=None):
        from pymongo.errors import PyMongoError
        from fastapi import HTTPException

        username = username.strip().lower()

        if not re.fullmatch(r"[a-z0-9_.-]{3,32}", username):
            raise ValueError("Invalid username")

        if capacity < 1:
            raise ValueError("Invalid account capacity")

        user = {
            "id": str(uuid4()),
            "username": username
        }

        document = {
            **user,
            "password_hash": hash_password(password),
            "created_at": int(time.time())
        }

        db = self.users.database
        guard = db["registration_control"]

        try:
            try:
                guard.update_one(
                    {"_id": "account_capacity"},
                    {"$setOnInsert": {"version": 0}},
                    upsert=True
                )
            except DuplicateKeyError:
                pass

            def transaction(session):
                result = guard.update_one(
                    {"_id": "account_capacity"},
                    {"$inc": {"version": 1}},
                    session=session
                )

                if result.matched_count != 1:
                    raise HTTPException(
                        503, "Registration temporarily unavailable"
                    )

                count = self.users.count_documents(
                    {},
                    limit=capacity,
                    session=session
                )

                if count >= capacity:
                    raise HTTPException(
                        503, "Public beta account capacity reached"
                    )

                if invite_hash is not None:
                    invite = db["registration_invites"].delete_one(
                        {
                            "_id": invite_hash,
                            "expires_at": {"$gt": datetime.now(timezone.utc)}
                        },
                        session=session
                    )
                    if invite.deleted_count != 1:
                        raise HTTPException(403, "Invitation is invalid or expired")

                self.users.insert_one(
                    dict(document),
                    session=session
                )

                return user

            with db.client.start_session() as session:
                return session.with_transaction(transaction)

        except DuplicateKeyError:
            raise ValueError("Username unavailable") from None

        except PyMongoError as exc:
            raise HTTPException(
                503, "Registration temporarily unavailable"
            ) from exc

    def authenticate(self, username, password):
        authenticated = self.authenticate_for_session(username, password)
        return authenticated[0] if authenticated else None

    def authenticate_for_session(self, username, password):

        row = self.users.find_one({
            "username": username.strip().lower()
        })

        encoded = (
            row["password_hash"]
            if row else self.dummy_password
        )

        valid = verify_password(password, encoded)

        if not row or not valid:
            return None

        return {
            "id": row["id"],
            "username": row["username"]
        }, row.get("session_version", 0)

    def create_session(self, user_id, expected_version=None):

        token = secrets.token_urlsafe(48)
        csrf = secrets.token_urlsafe(32)

        expires = int(time.time()) + self.SESSION_TTL

        account = self.users.find_one({"id": user_id}, {"session_version": 1})
        if account is None:
            raise ValueError("Account no longer exists")
        version = account.get("session_version", 0)
        if expected_version is not None and expected_version != version:
            raise ValueError("Account security settings changed")

        self.sessions.insert_one({
            "token_hash": self.digest(token),
            "user_id": user_id,
            "session_version": version,
            "csrf_hash": self.digest(csrf),
            "expires_at": datetime.fromtimestamp(
                expires, timezone.utc
            )
        })

        account = self.users.find_one({"id": user_id}, {"session_version": 1})
        if account is None or account.get("session_version", 0) != version:
            self.sessions.delete_one({
                "token_hash": self.digest(token),
                "user_id": user_id
            })

            raise ValueError("Account security settings changed")

        return {
            "token": token,
            "csrf": csrf,
            "expires_at": expires
        }

    def find_session(self, token):

        if not token or len(token) > 256:
            return None

        return self.sessions.find_one({
            "token_hash": self.digest(token),
            "expires_at": {
                "$gt": datetime.now(timezone.utc)
            }
        })

    def resolve_session(self, token):

        session = self.find_session(token)

        if not session:
            return None

        user = self.users.find_one(
            {"id": session["user_id"]},
            {"_id": 0, "id": 1, "username": 1, "session_version": 1}
        )

        if user is None or user.pop("session_version", 0) != session.get("session_version", 0):
            return None
        return user

    def verify_csrf(self, token, csrf):

        if not csrf or len(csrf) > 256:
            return False

        session = self.find_session(token)

        return bool(
            session and hmac.compare_digest(
                session["csrf_hash"],
                self.digest(csrf)
            )
        )

    def revoke_session(self, token):

        if not token or len(token) > 256:
            return

        self.sessions.delete_one({
            "token_hash": self.digest(token)
        })
