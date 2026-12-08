import asyncio
from pathlib import Path

from anyio import to_thread
from fastapi import HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from researchmind.auth.mongo_limiter import MongoRateLimiter
from researchmind.data_analysis.profile import MAX_FILE_BYTES, profile_dataset


CONTENT_TYPES = {
    ".csv": {"text/csv", "text/plain", "application/vnd.ms-excel", "application/octet-stream"},
    ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
              "application/zip", "application/octet-stream"}
}


def install_data_analysis(app, deployment, auth, web_root):
    slot = asyncio.Lock()
    user_limit = global_limit = None
    if deployment.public:
        counters = auth.users.database["rate_limits"]
        user_limit = MongoRateLimiter(counters, "dataset_profile", limit=6, window=300)
        global_limit = MongoRateLimiter(counters, "dataset_profile_global", limit=40, window=300)

    def check_limits(owner):
        return user_limit.allow(owner) and global_limit.allow("global")

    @app.get("/data", include_in_schema=False)
    async def data_page():
        return FileResponse(web_root / "data.html")

    @app.post("/api/data/profile")
    async def profile(file: UploadFile, request: Request):
        owner = getattr(request.state, "user", None)
        if owner is None:
            raise HTTPException(401, "Authentication required")

        extension = Path(file.filename or "").suffix.lower()
        content_type = (file.content_type or "application/octet-stream").split(";")[0].lower()
        if extension not in CONTENT_TYPES or content_type not in CONTENT_TYPES[extension]:
            raise HTTPException(415, "Select a CSV or XLSX file")
        if slot.locked():
            raise HTTPException(429, "Another dataset is being profiled. Try again shortly.")

        async with slot:
            if user_limit and not await to_thread.run_sync(check_limits, owner["id"]):
                raise HTTPException(429, "Dataset profiling limit reached")
            data = await file.read(MAX_FILE_BYTES + 1)
            if len(data) > MAX_FILE_BYTES:
                raise HTTPException(413, "Choose a file up to 2 MiB")
            try:
                return await to_thread.run_sync(profile_dataset, data, extension)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
