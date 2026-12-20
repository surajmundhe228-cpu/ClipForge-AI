"""ClipForge AI FastAPI entry point (personal local application)."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.routes import router
from backend.core.config import APP_NAME, APP_VERSION, FRONTEND_URL
from backend.core.errors import ClipForgeError
from backend.database import repository as repo
from backend.workers.queue import job_queue

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("clipforge")


@asynccontextmanager
async def lifespan(app: FastAPI):
    repo.init_repository()
    repo.recover_interrupted_jobs()
    logger.info("%s backend is ready on http://127.0.0.1:8000", APP_NAME)
    yield
    job_queue.shutdown()


app = FastAPI(
    title=f"{APP_NAME} API",
    version=APP_VERSION,
    description="Personal, local-only AI video clipping backend. No accounts, no payments, no cloud keys.",
    lifespan=lifespan,
)

# CLIPFORGE_FRONTEND_URL may hold one origin or a comma-separated list
# (for example the Render URL plus a custom domain).
FRONTEND_ORIGINS = [origin.strip().rstrip("/") for origin in FRONTEND_URL.split(",") if origin.strip()]
ALLOWED_ORIGINS = list({
    "http://localhost:3000", "http://127.0.0.1:3000", *FRONTEND_ORIGINS,
})

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Range", "Accept-Ranges", "Content-Length", "Content-Disposition"],
)

app.include_router(router)


ERROR_STATUS = {
    "FILE_TOO_LARGE": 413,
    "UNSUPPORTED_FORMAT": 415,
    "INVALID_URL": 400,
    "UNSUPPORTED_PLATFORM": 400,
    "JOB_NOT_FOUND": 404,
    "CLIP_FILE_MISSING": 404,
    "JOB_BUSY": 409,
    "SOURCE_UNAVAILABLE": 422,
    "DOWNLOAD_FAILED": 422,
    "INSUFFICIENT_DISK_SPACE": 507,
}


@app.exception_handler(ClipForgeError)
async def clipforge_error_handler(request: Request, exc: ClipForgeError):
    status = ERROR_STATUS.get(exc.code, 400)
    return JSONResponse(status_code=status, content={"error": exc.to_dict()})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(part) for part in first.get("loc", []) if part not in ("body", "query", "path"))
    message = first.get("msg") or "The request is not valid."
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "VALIDATION_ERROR", "title": "Invalid request", "message": f"{field + ': ' if field else ''}{message}"}},
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    logger.exception("Unhandled API error on %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "INTERNAL_ERROR", "title": "Unexpected server error", "message": "The backend hit an unexpected error. Check the backend terminal for details."}},
    )


@app.get("/")
def root():
    return {
        "app": APP_NAME, "version": APP_VERSION, "docs": "/docs", "api": "/api/health",
        "message": "Local backend is running. Open the frontend at http://localhost:3000",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=False)
