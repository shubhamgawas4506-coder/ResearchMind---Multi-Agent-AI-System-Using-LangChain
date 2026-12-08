"""Limited operational controls for explicitly provisioned administrators."""

import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse

from researchmind.auth.mongo_limiter import MongoRateLimiter


def install_admin_routes(app, store, registration_open):
    database = store.users.database
    invites = database["registration_invites"]
    invites.create_index("expires_at", expireAfterSeconds=0)
    invite_limiter = MongoRateLimiter(
        database["rate_limits"], namespace="admin_invites", limit=10, window=3600
    )

    def require_admin(request: Request):
        user = getattr(request.state, "user", None)
        if not user or not store.users.find_one(
            {"id": user["id"], "role": "admin"}, {"_id": 1}
        ):
            raise HTTPException(403, "Administrator access required")
        return user["id"]

    @app.get("/admin", include_in_schema=False, dependencies=[Depends(require_admin)])
    def admin_page():
        return FileResponse(Path(__file__).with_name("admin.html"))

    @app.get("/api/admin/overview", dependencies=[Depends(require_admin)])
    def overview():
        now = datetime.now(timezone.utc)
        day = now.date().isoformat()
        summary = {
            "accounts": store.users.count_documents({}),
            "accounts_with_sessions": len(store.sessions.distinct(
                "user_id", {"expires_at": {"$gt": now}}
            )),
            "registration_open": registration_open,
            "active_invites": invites.count_documents({"expires_at": {"$gt": now}}),
            "usage_date_utc": day
        }
        for label, collection in (
            ("demo_runs_today", "demo_daily_quotas"),
            ("live_runs_today", "daily_quotas")
        ):
            usage = database[collection].find_one({"_id": day}, {"total": 1})
            summary[label] = usage["total"] if usage else 0
        summary["provider_usage"] = list(database["provider_usage"].find(
            {"period": {"$in": [day, day[:7]]}},
            {"_id": 0, "expires_at": 0}
        ).sort("provider", 1))
        return summary

    @app.post("/api/admin/invites", status_code=201, dependencies=[Depends(require_admin)])
    def create_invite():
        if not registration_open:
            raise HTTPException(403, "Registration is disabled")
        if not invite_limiter.allow("global"):
            raise HTTPException(429, "Hourly invitation limit reached")

        token = secrets.token_urlsafe(32)
        expires = datetime.now(timezone.utc) + timedelta(hours=24)
        invites.insert_one({"_id": store.digest(token), "expires_at": expires})
        return {"invite": token, "expires_at": expires}
