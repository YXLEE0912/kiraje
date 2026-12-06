# OWNER: Person A
"""POST /api/assistant/query — grounded business assistant.

Python computes the facts (app/services/assistant_facts.py); ILMU only phrases
the answer (app/services/ilmu_assistant.py); the number guard rejects any answer
with a number not in the facts. Stateless: nothing is stored, no chat history.
ILMU failures fall back to the template answer instead of erroring (CONTRACT.md
shape is preserved; `fallbackReason` is an additive, nullable field).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import AssistantAnswer, AssistantQuery
from app.services.assistant_facts import build_facts, template_answer
from app.services.ilmu_assistant import phrase_answer
from app.services.ilmu_client import get_ilmu_client
from app.routers.ingest import _log_ilmu_failure

logger = logging.getLogger("kiraje.assistant")

router = APIRouter(prefix="/api/assistant")


@router.post("/query", response_model=AssistantAnswer)
def query(body: AssistantQuery, ilmu=Depends(get_ilmu_client), db: Session = Depends(get_db)):
    facts = build_facts(db, body.question)
    try:
        return phrase_answer(ilmu, body.question, facts, body.language)
    except Exception as exc:  # quota, transport, bad JSON — logged like ingest (no
        _log_ilmu_failure("/api/assistant/query", exc)  # content), then template fallback
        logger.info("assistant template fallback used language=%s", body.language)
        return AssistantAnswer(text=template_answer(body.language, facts),
                               fallback_reason="ilmu_unavailable")
