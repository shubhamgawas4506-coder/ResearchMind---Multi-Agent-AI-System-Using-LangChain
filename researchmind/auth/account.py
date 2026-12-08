"""Authenticated account security operations."""

import asyncio
import os
from datetime import datetime, timezone

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from pymongo import ReturnDocument

from researchmind.auth.passwords import (
    hash_password,
    verify_password
)
from researchmind.auth.mongo_limiter import MongoRateLimiter


class PasswordChange(BaseModel):
    current_password: str = Field(
        min_length=1, max_length=128
    )
    new_password: str = Field(
        min_length=12, max_length=128
    )


class PasswordConfirmation(BaseModel):
    password: str = Field(
        min_length=1, max_length=128
    )


class AccountDeletion(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirmation: str = Field(min_length=1, max_length=32)


def install_account_routes(app, store):
    limiter = MongoRateLimiter(
        store.users.database["rate_limits"],
        namespace="account_security",
        limit=5,
        window=300
    )

    async def require_user(request):
        user = getattr(request.state, "user", None)

        if not user:
            raise HTTPException(
                401, "Authentication required"
            )

        if not await asyncio.to_thread(
            limiter.allow, user["id"]
        ):
            raise HTTPException(
                429, "Too many account security requests"
            )

        return user

    def change_password(owner, current, new):
        row = store.users.find_one({"id": owner})

        if not row or not verify_password(
            current, row["password_hash"]
        ):
            raise HTTPException(
                403, "Incorrect current password"
            )

        if current == new:
            raise HTTPException(
                400, "Choose a different password"
            )

        try:
            encoded = hash_password(new)
        except ValueError:
            raise HTTPException(
                400, "Invalid new password"
            ) from None

        invalidate_sessions(owner, row, {"password_hash": encoded})

    def invalidate_sessions(owner, row, updates=None):
        change = {"$inc": {"session_version": 1}}
        if updates:
            change["$set"] = updates

        updated = store.users.find_one_and_update(
            {
                "id": owner,
                "password_hash": row["password_hash"]
            },
            change,
            projection={"session_version": 1},
            return_document=ReturnDocument.AFTER
        )

        if updated is None:
            raise HTTPException(
                409, "Account changed. Please retry."
            )

        store.sessions.delete_many({
            "user_id": owner,
            "$or": [
                {"session_version": {"$exists": False}},
                {"session_version": {"$lt": updated["session_version"]}}
            ]
        })

    def revoke_sessions(owner, password):
        row = store.users.find_one({"id": owner})

        if not row or not verify_password(
            password, row["password_hash"]
        ):
            raise HTTPException(
                403, "Incorrect password"
            )

        invalidate_sessions(owner, row)

    def signed_out_response(message):
        response = JSONResponse({
            "success": True,
            "authenticated": False,
            "message": message
        })

        response.delete_cookie("rm_session", path="/")
        response.delete_cookie("rm_csrf", path="/")
        response.headers["Cache-Control"] = "no-store"

        return response

    @app.post("/api/account/password")
    async def update_password(
        body: PasswordChange, request: Request
    ):
        user = await require_user(request)

        await asyncio.to_thread(
            change_password,
            user["id"],
            body.current_password,
            body.new_password
        )

        return signed_out_response(
            "Password changed. Please sign in again."
        )

    @app.post("/api/account/sessions/revoke")
    async def logout_everywhere(
        body: PasswordConfirmation, request: Request
    ):
        user = await require_user(request)

        await asyncio.to_thread(
            revoke_sessions,
            user["id"],
            body.password
        )

        return signed_out_response(
            "All sessions revoked."
        )


    def export_account_data(owner):
        account = store.users.find_one(
            {"id": owner},
            {
                "_id": 0,
                "id": 1,
                "username": 1,
                "created_at": 1
            }
        )

        if not account:
            raise HTTPException(
                404, "Account not found"
            )

        collection = store.users.database["research_runs"]

        allowed_fields = {
            "run_id": 1,
            "topic": 1,
            "mode": 1,
            "status": 1,
            "created_at": 1,
            "payload.report": 1,
            "payload.sources": 1,
            "payload.complete": 1,
            "payload.demo": 1,
            "_id": 0
        }

        records = list(
            collection.find(
                {"owner": owner},
                allowed_fields
            ).sort("created_at", -1)
        )
        conversations = list(store.users.database["conversations"].find(
            {"owner": owner}, {"_id": 0, "owner": 0}
        ).sort("updated_at", -1))
        from researchmind.chat.memory import MongoPersonalMemory

        return {
            "format_version": 2,
            "application": "ResearchMind",
            "exported_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "account": account,
            "research_count": len(records),
            "research": records,
            "conversations": conversations,
            "memory": MongoPersonalMemory(store).get(owner)
        }

    @app.post("/api/account/export")
    async def export_account(
        body: PasswordConfirmation,
        request: Request
    ):
        user = await require_user(request)

        row = await asyncio.to_thread(
            store.users.find_one,
            {"id": user["id"]}
        )

        if not row or not await asyncio.to_thread(
            verify_password,
            body.password,
            row["password_hash"]
        ):
            raise HTTPException(
                403, "Incorrect password"
            )

        data = await asyncio.to_thread(
            export_account_data,
            user["id"]
        )

        return JSONResponse(
            content=data,
            headers={
                "Content-Disposition":
                    'attachment; filename="researchmind-account-export.json"',
                "Cache-Control": "no-store, private",
                "X-Content-Type-Options": "nosniff"
            }
        )


    @app.post("/api/account/delete")
    async def permanently_delete_account(
        body: AccountDeletion,
        request: Request
    ):
        if os.getenv(
            "RESEARCH_ACCOUNT_DELETION_ENABLED", "0"
        ) != "1":
            raise HTTPException(
                403, "Account deletion is not enabled"
            )

        user = await require_user(request)

        if body.confirmation != "DELETE":
            raise HTTPException(
                400, "Explicit DELETE confirmation required"
            )

        from researchmind.auth.deletion import delete_account

        await asyncio.to_thread(
            delete_account,
            store,
            user["id"],
            body.password
        )

        return signed_out_response(
            "Account permanently deleted."
        )
