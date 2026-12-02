import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db, init_db
from app.routers import assistant, dashboard, export, ingest, ingest_csv, orders, transactions

logger = logging.getLogger("kiraje.startup")


def _ilmu_configured() -> bool:
    return bool(settings.ilmu_api_key and settings.ilmu_base_url)


def _version() -> str:
    sha = os.environ.get("RAILWAY_GIT_COMMIT_SHA", "")
    return sha[:7] if sha else "local"


def _db_path() -> str:
    if settings.database_url.startswith("sqlite:///"):
        return settings.database_url.removeprefix("sqlite:///")
    return settings.database_url.split("@")[-1]  # non-sqlite: host only, no credentials


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not _ilmu_configured():  # names only, never the values
        logger.warning("ILMU not configured: ILMU_API_KEY or ILMU_BASE_URL missing; extraction endpoints will fail")
    init_db()
    yield


app = FastAPI(title="KiraJe API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (dashboard.router, ingest.router, ingest_csv.router, orders.router, transactions.router, assistant.router, export.router):
    app.include_router(r)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    ilmu = "configured" if _ilmu_configured() else "missing"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "error", "db": "error", "version": _version(), "ilmu": ilmu}, status_code=503)
    return {"status": "ok", "db": "ok", "version": _version(), "dbPath": _db_path(), "ilmu": ilmu}
