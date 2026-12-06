import asyncio
import os

from contextvars import ContextVar

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from researchmind.auth.store import AuthStore
from researchmind.auth.limiter import RateLimiter


current_owner = ContextVar(
    "research_owner",
    default="local"
)


class Credentials(BaseModel):

    username: str = Field(
        min_length=3,
        max_length=32
    )

    password: str = Field(
        min_length=1,
        max_length=128
    )


def install_auth(
    app,
    db_path=None,
    enabled=True,
    store=None,
    public_deployment=False,
    public_registration=False
):

    store = store if store is not None else AuthStore(db_path)

    def build_limiter(namespace, limit, window):
        if public_deployment:
            from researchmind.auth.mongo_limiter import MongoRateLimiter

            return MongoRateLimiter(
                store.users.database["rate_limits"],
                namespace=namespace,
                limit=limit,
                window=window
            )

        return RateLimiter(limit=limit, window=window)

    login_limit = build_limiter(
        namespace="login_limit",
        limit=10,
        window=60
    )

    global_auth_limit = build_limiter(
        namespace="global_auth_limit",
        limit=30,
        window=60
    )

    account_auth_limit = build_limiter(
        namespace="account_auth_limit",
        limit=10,
        window=60
    )

    research_limit = build_limiter(
        namespace="research_limit",
        limit=5,
        window=60
    )

    registration_daily_limit = None
    account_capacity = None

    if public_deployment:
        daily = int(os.getenv(
            "RESEARCH_REGISTRATION_DAILY_LIMIT", "20"
        ))

        account_capacity = int(os.getenv(
            "RESEARCH_ACCOUNT_CAPACITY", "100"
        ))

        if min(daily, account_capacity) < 1:
            raise RuntimeError("Invalid registration limits")

        registration_daily_limit = build_limiter(
            namespace="registration_daily",
            limit=daily,
            window=86400
        )

    def check_registration_capacity():
        if registration_daily_limit is None:
            return

        try:
            count = store.users.count_documents(
                {}, limit=account_capacity
            )

            permitted = (
                count < account_capacity
                and registration_daily_limit.allow("global")
            )

        except Exception as exc:
            raise HTTPException(
                503, "Registration temporarily unavailable"
            ) from exc

        if count >= account_capacity:
            raise HTTPException(
                503, "Public beta account capacity reached"
            )

        if not permitted:
            raise HTTPException(
                429, "Daily registration limit reached"
            )

    secure_cookie = (
        os.getenv("RESEARCH_SECURE_COOKIES") == "1"
    )

    app.state.auth_store = store

    @app.middleware("http")
    async def authenticate_request(request: Request, call_next):

        path = request.url.path

        public = (
            path.startswith("/static/")
            or path in {
                "/login",
                "/favicon.ico",
                "/api/health",
                "/api/auth/login",
                "/api/auth/register"
            }
        )

        if not enabled or public:
            return await call_next(request)

        token = request.cookies.get("rm_session")

        user = await asyncio.to_thread(
            store.resolve_session,
            token
        )

        if not user:

            if path == "/":
                return RedirectResponse("/login", status_code=303)

            return JSONResponse(
                {"detail": "Authentication required"},
                status_code=401
            )

        if request.method not in {"GET", "HEAD", "OPTIONS"}:

            valid = await asyncio.to_thread(
                store.verify_csrf,
                token,
                request.headers.get("X-CSRF-Token")
            )

            if not valid:

                return JSONResponse(
                    {"detail": "Invalid CSRF token"},
                    status_code=403
                )

        if path in {
            "/api/research",
            "/api/research/stream"
        }:

            research_limit.cleanup()

            if not await asyncio.to_thread(research_limit.allow, user["id"]):

                return JSONResponse(
                    {"detail": "Research rate limit exceeded"},
                    status_code=429,
                    headers={"Retry-After": "60"}
                )

        request.state.user = user

        context = current_owner.set(user["id"])

        try:

            return await call_next(request)

        finally:

            current_owner.reset(context)

    def check_login_limit(request, username):

        if public_deployment:

            global_auth_limit.cleanup()
            account_auth_limit.cleanup()

            if (
                not global_auth_limit.allow("global")
                or not account_auth_limit.allow(
                    username.strip().lower()
                )
            ):
                raise HTTPException(
                    429,
                    "Too many authentication attempts",
                    headers={"Retry-After": "60"}
                )


        login_limit.cleanup()

        address = (
            request.client.host
            if request.client else "unknown"
        )

        if not login_limit.allow(address):

            raise HTTPException(
                429,
                "Too many authentication attempts",
                headers={"Retry-After": "60"}
            )

    def session_response(user, session):

        response = JSONResponse({
            "user": user,
            "authenticated": True
        })

        response.set_cookie(
            "rm_session",
            session["token"],
            httponly=True,
            secure=secure_cookie,
            samesite="strict",
            max_age=store.SESSION_TTL,
            path="/"
        )

        response.set_cookie(
            "rm_csrf",
            session["csrf"],
            httponly=False,
            secure=secure_cookie,
            samesite="strict",
            max_age=store.SESSION_TTL,
            path="/"
        )

        return response

    @app.post("/api/auth/register")
    async def register(body: Credentials, request: Request):

        if public_deployment and not public_registration:
            raise HTTPException(
                403, "Public registration is disabled"
            )

        await asyncio.to_thread(check_login_limit, request, body.username)

        await asyncio.to_thread(check_registration_capacity)

        try:

            if public_deployment and os.getenv(
                "RESEARCH_ATOMIC_REGISTRATION", "0"
            ) == "1":
                user = await asyncio.to_thread(
                    store.register_with_capacity,
                    body.username,
                    body.password,
                    account_capacity
                )
            else:
                user = await asyncio.to_thread(
                    store.register,
                    body.username,
                    body.password
                )

        except ValueError as exc:

            raise HTTPException(
                400,
                str(exc)
            ) from exc

        await asyncio.to_thread(
            store.revoke_session,
            request.cookies.get("rm_session")
        )

        try:
            session = await asyncio.to_thread(
                store.create_session,
                user["id"]
            )
        except ValueError as exc:
            raise HTTPException(
                401, "Account no longer exists"
            ) from exc

        return session_response(user, session)

    @app.post("/api/auth/login")
    async def login(body: Credentials, request: Request):

        await asyncio.to_thread(check_login_limit, request, body.username)

        user = await asyncio.to_thread(
            store.authenticate,
            body.username,
            body.password
        )

        if not user:

            raise HTTPException(
                401,
                "Invalid username or password"
            )

        await asyncio.to_thread(
            store.revoke_session,
            request.cookies.get("rm_session")
        )

        try:
            session = await asyncio.to_thread(
                store.create_session,
                user["id"]
            )
        except ValueError as exc:
            raise HTTPException(
                401, "Account no longer exists"
            ) from exc

        return session_response(user, session)

    @app.get("/api/auth/me")
    async def me(request: Request):

        user = getattr(
            request.state,
            "user",
            None
        )

        if not user:
            raise HTTPException(401, "Authentication required")

        return {"user": user}

    @app.post("/api/auth/logout")
    async def logout(request: Request):

        await asyncio.to_thread(
            store.revoke_session,
            request.cookies.get("rm_session")
        )

        response = JSONResponse({
            "authenticated": False
        })

        response.delete_cookie("rm_session", path="/")
        response.delete_cookie("rm_csrf", path="/")

        return response

    if public_deployment:
        from researchmind.auth.account import install_account_routes
        install_account_routes(app, store)
