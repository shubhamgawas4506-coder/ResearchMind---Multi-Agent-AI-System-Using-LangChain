import asyncio
import json
import logging
import os
import tempfile

from pathlib import Path
from typing import Literal
from types import SimpleNamespace

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pymongo.errors import PyMongoError
from researchmind.core.events import event_sink
from researchmind.api.documents import save_pdf
from researchmind.api.security import BodyLimitMiddleware
from pydantic import BaseModel, Field

from researchmind.api.service import execute_research
from researchmind.memory.backend import create_storage
from researchmind.api.deployment import DeploymentConfig
from researchmind.api.quota import DailyQuota
from researchmind.api.policy import PublicPolicy
from researchmind.gateway.admission import GROQ_FREE_MODEL, ProviderAdmission
from researchmind.chat.routes import install_chat
from researchmind.data_analysis.routes import install_data_analysis
from researchmind.auth.integration import (
    install_auth,
    current_owner
)


ROOT = Path(__file__).resolve().parents[2]
VERSION = "3.0.0a1"

load_dotenv(ROOT / ".env")


class ResearchRequest(BaseModel):

    topic: str = Field(min_length=3, max_length=2000)

    mode: Literal[
        "quick", "deep", "academic", "document"
    ] = "quick"

    provider: Literal["groq", "ollama"] = "groq"

    demo: bool = True

    max_calls: int = Field(default=5, ge=3, le=6)

    max_revisions: int = Field(default=1, ge=0, le=2)

    document_text: str = Field(
        default="", max_length=100000
    )


    pdf_base64: str = Field(
        default="", max_length=7_000_000
    )

    allow_external_document: bool = False


def create_app(db_path=None, auth_required=True):

    app = FastAPI(
        title="ResearchMind API",
        version=VERSION
    )

    deployment = DeploymentConfig()

    if deployment.public and (
        not auth_required or db_path is not None
    ):
        raise RuntimeError(
            "Public deployment requires authenticated cloud storage"
        )

    memory, auth_store = create_storage(db_path)

    quota = None
    demo_quota = None
    provider_admission = None
    policy = PublicPolicy()

    if deployment.public:

        demo_quota = DailyQuota(
            memory.collection.database["demo_daily_quotas"],
            global_limit=policy.demo_global,
            user_limit=policy.demo_user
        )

    if deployment.public:
        provider_admission = ProviderAdmission(
            memory.collection.database["provider_usage"]
        )
        quota = DailyQuota(
            memory.collection.database["daily_quotas"],
            global_limit=deployment.global_limit,
            user_limit=deployment.user_limit
        )

    app.add_middleware(
        BodyLimitMiddleware,
        max_bytes=8_000_000
    )

    install_auth(
        app,
        enabled=auth_required,
        store=auth_store,
        public_deployment=deployment.public,
        public_registration=policy.registration
    )
    install_chat(app, auth_store, deployment, policy, provider_admission, ROOT / "web")
    install_data_analysis(app, deployment, auth_store, ROOT / "web")

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        return JSONResponse(
            {"detail": [
                {"loc": error["loc"], "type": error["type"]}
                for error in exc.errors()
            ]},
            status_code=422
        )

    @app.exception_handler(PyMongoError)
    async def storage_unavailable(request, exc):
        logging.getLogger(__name__).warning("Database operation failed: %s", type(exc).__name__)
        return JSONResponse({"detail": "Storage unavailable"}, status_code=503)

    semaphore = asyncio.Semaphore(1)


    @app.middleware("http")
    async def local_access(request: Request, call_next):

        allowed_clients = {
            "127.0.0.1", "::1", "localhost", "testclient"
        }

        allowed_hosts = {
            "127.0.0.1", "::1", "localhost"
        }

        def secure(response):

            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; "
                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; "
                "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
            )
            response.headers["Permissions-Policy"] = (
                "camera=(), microphone=(), geolocation=()"
            )

            if deployment.public:
                response.headers["Strict-Transport-Security"] = (
                    "max-age=31536000"
                )

            return response

        if deployment.public:
            allowed_hosts = {deployment.host}

        if (
            not deployment.public
            and request.client
            and request.client.host not in allowed_clients
        ):

            return secure(JSONResponse(
                {"detail": "Local access only"},
                status_code=403
            ))

        if request.url.hostname not in allowed_hosts:

            return secure(JSONResponse(
                {"detail": "Invalid host"},
                status_code=403
            ))

        origin = request.headers.get("origin")

        expected_origin = (
            deployment.origin
            if deployment.public
            else str(request.base_url).rstrip("/")
        )

        if origin and origin != expected_origin:

            return secure(JSONResponse(
                {"detail": "Cross-origin request denied"},
                status_code=403
            ))

        return secure(await call_next(request))

    @app.get("/api/health")
    async def health():

        return {
            "status": "healthy",
            "version": VERSION,
            "live_enabled": (
                os.getenv("RESEARCH_LIVE_ENABLED") == "1"
            )
        }

    def validate_research(body):

        if deployment.public and not body.demo and body.provider == "ollama":
            raise HTTPException(
                400, "Ollama is available only in local deployments"
            )

        if body.pdf_base64 and body.mode != "document":
            raise HTTPException(
                400, "PDF requires document mode"
            )

        if (
            body.mode == "document"
            and not body.demo
            and body.provider == "groq"
            and not body.allow_external_document
        ):
            raise HTTPException(
                400, "External document processing requires consent"
            )

    async def check_live_access(body):

        if body.demo or not deployment.public:
            return

        if (
            os.getenv("RESEARCH_SHARED_FREE_KEYS_CONFIRMED") != "1"
            or os.getenv("GROQ_MODEL", GROQ_FREE_MODEL) != GROQ_FREE_MODEL
        ):
            raise HTTPException(503, "Shared free research providers are not configured")

        user = await asyncio.to_thread(
            auth_store.users.find_one,
            {"id": current_owner.get()},
            {"username": 1}
        )

        if not user or not policy.live_allowed(user["username"]):
            raise HTTPException(
                403, "Live research requires approved access"
            )

    @app.post("/api/research")
    async def research(body: ResearchRequest):

        validate_research(body)

        if not body.topic.strip():
            raise HTTPException(400, "Research topic required")

        if not body.demo and (
            os.getenv("RESEARCH_LIVE_ENABLED") != "1"
        ):
            raise HTTPException(
                403, "Live research is disabled"
            )

        if (
            body.mode == "document"
            and not body.document_text.strip()
            and not body.pdf_base64
        ):
            raise HTTPException(400, "Document text required")

        await check_live_access(body)

        if semaphore.locked():
            raise HTTPException(
                429, "Another research run is active"
            )

        async with semaphore:

            active_quota = demo_quota if body.demo else quota

            if deployment.public:

                count = await asyncio.to_thread(
                    memory.collection.count_documents,
                    {"owner": current_owner.get()},
                    limit=policy.report_limit
                )

                if count >= policy.report_limit:
                    raise HTTPException(
                        409,
                        "Report storage limit reached. Delete an old report."
                    )

            if active_quota is not None:

                try:
                    reserve = active_quota.reserve

                    if deployment.public and os.getenv(
                        "RESEARCH_ACCOUNT_DELETION_ENABLED", "0"
                    ) == "1":
                        reserve = active_quota.reserve_existing_account

                    permitted = await asyncio.to_thread(
                        reserve, current_owner.get()
                    )
                except Exception:
                    raise HTTPException(
                        503, "Research quota service unavailable"
                    )

                if not permitted:
                    raise HTTPException(
                        429, "Daily research limit reached"
                    )

            try:

                with tempfile.TemporaryDirectory() as directory:

                    options = SimpleNamespace(
                        **body.model_dump(),
                        documents=[],
                        provider_admission=provider_admission
                    )

                    if body.mode == "document":

                        if body.pdf_base64:

                            path = await asyncio.to_thread(
                                save_pdf,
                                body.pdf_base64,
                                directory
                            )

                        else:

                            path = Path(directory) / "document.txt"

                            path.write_text(
                                body.document_text,
                                encoding="utf-8"
                            )

                        options.documents.append(path)

                    result = await asyncio.wait_for(
                        execute_research(options),
                        timeout=900
                    )

                if deployment.public and not policy.report_fits(result):
                    raise HTTPException(
                        413, "Generated report exceeds storage limit"
                    )

                if deployment.public and os.getenv(
                    "RESEARCH_ACCOUNT_DELETION_ENABLED", "0"
                ) == "1":
                    from researchmind.auth.deletion import (
                        save_owned_research
                    )

                    await asyncio.to_thread(
                        save_owned_research,
                        memory,
                        result,
                        current_owner.get(),
                        policy.report_limit
                    )
                else:
                    await asyncio.to_thread(
                        memory.save,
                        result,
                        owner=current_owner.get()
                    )

                return result

            except HTTPException:
                raise

            except TimeoutError:

                raise HTTPException(
                    504, "Research execution timed out"
                )

            except ValueError as exc:

                raise HTTPException(
                    400, "Invalid research input"
                ) from exc

            except Exception as exc:

                logging.getLogger(__name__).error(
                    "Research failed: %s",
                    type(exc).__name__
                )

                raise HTTPException(
                    500, "Research execution failed"
                )


    @app.post("/api/research/stream")
    async def research_stream(body: ResearchRequest):

        validate_research(body)

        if not body.demo and (
            os.getenv("RESEARCH_LIVE_ENABLED") != "1"
        ):
            raise HTTPException(
                403, "Live research is disabled"
            )

        await check_live_access(body)

        owner = current_owner.get()

        async def stream():

            queue = asyncio.Queue()

            async def execute():

                owner_token = current_owner.set(owner)

                token = event_sink.set(
                    lambda event: queue.put_nowait({
                        "type": "event",
                        "data": event
                    })
                )

                try:

                    result = await research(body)

                    await queue.put({
                        "type": "result",
                        "data": result
                    })

                except HTTPException as exc:

                    await queue.put({
                        "type": "error",
                        "message": str(exc.detail)
                    })

                except Exception:

                    await queue.put({
                        "type": "error",
                        "message": "Research execution failed"
                    })

                finally:

                    event_sink.reset(token)
                    current_owner.reset(owner_token)
                    queue.put_nowait(None)

            task = asyncio.create_task(execute())

            try:

                while True:

                    try:

                        item = await asyncio.wait_for(
                            queue.get(),
                            timeout=15
                        )

                    except TimeoutError:

                        yield '{"type":"heartbeat"}\n'
                        continue

                    if item is None:
                        break

                    yield json.dumps(
                        item,
                        ensure_ascii=False,
                        default=str
                    ) + "\n"

            finally:

                if not task.done():
                    task.cancel()

                await asyncio.gather(
                    task,
                    return_exceptions=True
                )

        return StreamingResponse(
            stream(),
            media_type="application/x-ndjson",
            headers={
                "X-Accel-Buffering": "no"
            }
        )

    @app.get("/api/history")
    async def history(query: str = ""):

        if len(query) > 500:
            raise HTTPException(400, "Search query too long")

        if query:
            return await asyncio.to_thread(
                memory.search, query, owner=current_owner.get()
            )

        return await asyncio.to_thread(
            memory.history, owner=current_owner.get()
        )

    @app.get("/api/history/{run_id}")
    async def get_run(run_id: str):

        result = await asyncio.to_thread(
            memory.get, run_id, owner=current_owner.get()
        )

        if result is None:
            raise HTTPException(404, "Research not found")

        return result

    @app.delete("/api/history/{run_id}")
    async def delete_run(run_id: str):

        deleted = await asyncio.to_thread(
            memory.delete, run_id, owner=current_owner.get()
        )

        if not deleted:
            raise HTTPException(404, "Research not found")

        return {"deleted": True}


    @app.get("/api/analytics")
    async def analytics():

        from researchmind.reports.analytics import (
            calculate_analytics
        )

        return await asyncio.to_thread(
            calculate_analytics, memory, owner=current_owner.get()
        )

    @app.get("/api/export/{run_id}/{format}")
    async def export_report(run_id: str, format: str):

        from fastapi.responses import Response
        from researchmind.reports.exporter import (
            generate_export, EXPORTERS
        )

        if format not in EXPORTERS:
            raise HTTPException(
                400, "Unsupported export format"
            )

        result = await asyncio.to_thread(
            memory.get, run_id, owner=current_owner.get()
        )

        if result is None:
            raise HTTPException(404, "Research not found")

        content, media_type = await asyncio.to_thread(
            generate_export, result, format
        )

        return Response(
            content=content,
            media_type=media_type,
            headers={
                "Content-Disposition":
                    f'attachment; filename="research-report.{format}"'
            }
        )

    app.mount(
        "/static",
        StaticFiles(directory=ROOT / "web"),
        name="static"
    )

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon():

        return FileResponse(
            ROOT / "web/favicon.svg",
            media_type="image/svg+xml"
        )

    @app.get("/login", include_in_schema=False)
    async def login_page():

        return FileResponse(ROOT / "web/login.html")

    @app.get("/")
    async def home():

        return FileResponse(ROOT / "web/index.html")

    return app


app = create_app()
