from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings


def _ensure_dirs() -> None:
    """Create DATA_DIR and the SQLite file's parent dir so a first boot on an
    empty /data volume works (create_all would otherwise fail)."""
    Path(settings.data_dir).mkdir(parents=True, exist_ok=True)
    if settings.database_url.startswith("sqlite:///"):
        path = settings.database_url.removeprefix("sqlite:///")
        if path and path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)


_ensure_dirs()
_sqlite = settings.database_url.startswith("sqlite")
engine = create_engine(
    settings.database_url, connect_args={"check_same_thread": False} if _sqlite else {}
)

if _sqlite:

    @event.listens_for(engine, "connect")
    def _pragmas(conn, _record):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


def init_db() -> None:
    from app import models  # noqa: F401  (registers tables)

    models.Base.metadata.create_all(engine)
    _migrate(models)


def _migrate(models) -> None:
    """create_all never ALTERs existing tables. v2.2: add transactions.
    fulfillment_status; backfill existing SALES to 'completed' (their stock was
    already deducted at save time under v2.1 — do NOT deduct again). Expenses
    stay NULL. Idempotent.
    # ponytail: hand-rolled column check; real migrations when a 2nd column change lands.
    """
    with engine.begin() as conn:
        cols = [r[1] for r in conn.exec_driver_sql("PRAGMA table_info(transactions)")]
        if cols and "fulfillment_status" not in cols:
            conn.exec_driver_sql(
                "ALTER TABLE transactions ADD COLUMN fulfillment_status VARCHAR")
            conn.exec_driver_sql(
                "UPDATE transactions SET fulfillment_status = 'completed' WHERE type = 'sale'")
