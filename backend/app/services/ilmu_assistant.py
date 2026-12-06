# OWNER: Person A
"""ILMU phrasing for the business assistant. The facts are computed in Python
(assistant_facts.build_facts); the model only words the answer and never does
maths. The number guard below discards any answer containing a number that is
not in the facts — that is the assistant's trust layer.
"""
from __future__ import annotations

import logging
import re

from app.schemas import AssistantAnswer, Citation
from app.services.assistant_facts import template_answer
from app.services.ilmu_client import IlmuClient

logger = logging.getLogger("kiraje.assistant")

SYSTEM_TEMPLATE = """You are a friendly assistant for a Malaysian home-baking business.
You are given the business owner's question and a FACTS object computed from their
ledger. Rules (STRICT):
- Answer ONLY from the FACTS. If the facts don't cover the question, say so plainly
  (e.g. "Sorry, I don't have that info") — do not guess.
- NEVER invent customers, numbers or products. Use only names and figures that
  appear in the FACTS.
- Reply in the same language as the question: Malay (BM), English, Chinese or
  Manglish.
- Keep it short and friendly, 1–3 sentences plus a short list if one fits.
- Format money as RM12.00 (two decimals).
- No financing, loan, tax or legal advice. If the question asks for it (e.g. loans,
  TEKUN, tax filing), politely decline and point them to the official source.

Return ONLY a JSON object with exactly these keys:
{"answer": string, "usedFacts": [string]}  // usedFacts = keys of FACTS you actually used
"""

# Questions asking for financing/loan/tax/legal advice get a citation + disclaimer
# (CONTRACT.md: includeDisclaimer true, TEKUN citation for loan questions).
_ADVICE_RE = re.compile(
    r"loan|pinjaman|tekun|tax|cukai|taxa|法律|贷款|税务|legal|sue| lawsuit", re.IGNORECASE)
_ADVICE_HINT_RE = re.compile(r"loan|pinjaman|tekun|贷款", re.IGNORECASE)

TEKUN_CITATION = Citation(label="TEKUN Nasional", url="https://www.tekun.gov.my")


def _collect_facts_numbers(facts: dict) -> set[float]:
    """Every numeric value that appears anywhere in the facts object — both the
    JSON numbers and digits inside strings (e.g. the period label's dates)."""
    out: set[float] = set()

    def walk(v) -> None:
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            out.add(round(float(v), 2))
        elif isinstance(v, str):
            for m in _NUM_RE.finditer(v):
                out.add(round(float(m.group()), 2))
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)

    walk(facts)
    return out


_NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def _answer_numbers_ok(answer: str, fact_numbers: set[float]) -> bool:
    """True when every number in the answer exists in the facts (RM formatting,
    trailing zeros and minus sign tolerated; integers of small counts 0–12 are
    harmless phrasing, not claims)."""
    for m in _NUM_RE.finditer(answer):
        n = round(float(m.group()), 2)
        if n <= 12 and n == int(n) and n not in fact_numbers:
            continue  # ponytail: small counts pass; tighten to exact-set if it misfires
        if n not in fact_numbers and -n not in fact_numbers:  # "RM-371.00" -> 371 vs fact -371
            return False
    return True


def phrase_answer(client: IlmuClient, question: str, facts: dict, language: str) -> AssistantAnswer:
    """ILMU call + number guard. Returns an answer, never raises on model output
    (quota/transport errors propagate to the router, which falls back)."""
    if _ADVICE_RE.search(question):
        answer, used = _decline(question)
    else:
        parsed = client.chat_json(SYSTEM_TEMPLATE,
                                  f"Question: {question}\n\nFACTS:\n{facts}")
        answer = (parsed.get("answer") or "").strip()
        used = parsed.get("usedFacts") or []
        if not answer:
            raise ValueError("empty answer")
        if not _answer_numbers_ok(answer, _collect_facts_numbers(facts)):
            # Trust layer: a number the facts don't contain -> reject, template.
            logger.warning("assistant number guard rejected ILMU answer (route=/api/assistant/query)")
            answer, used = template_answer(language, facts), ["period", "moneyCollected", "unpaidTotal"]
    return AssistantAnswer(
        text=answer,
        citations=[TEKUN_CITATION] if _ADVICE_HINT_RE.search(question) else None,
        include_disclaimer=bool(_ADVICE_RE.search(question)),
    )


def _decline(question: str) -> tuple[str, str]:
    """Out-of-scope (financing/loan/tax/legal) decline, language-matched."""
    q = question.lower()
    if re.search(r"[一-鿿]", question):
        return ("不好意思，我无法提供贷款、税务或法律方面的建议。建议您咨询相关专业机构或官方网站。"), []
    if any(k in q for k in ("pinjaman", "cukai", "nasihat", "boleh tak", "macam mana")):
        return ("Maaf, saya tidak boleh beri nasihat kewangan, pinjaman, cukai atau "
                "undang-undang. Sila rujuk TEKUN Nasional untuk info pinjaman."), []
    return ("Sorry, I can't give financing, loan, tax or legal advice. "
            "For loans, check TEKUN Nasional's official site."), []
