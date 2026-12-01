"""ILMU extraction smoke test on real (anonymised) chats & receipts. OWNER: Person A.

Usage: .venv/Scripts/python.exe scripts/try_ilmu.py
Reads config from backend/.env. Sleeps between calls to stay well under 60 req/min.
"""
from __future__ import annotations

import mimetypes
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from pydantic import ValidationError  # noqa: E402
from app.schemas import OrderDraft, ReceiptDraft  # noqa: E402
from app.services.ilmu_client import IlmuClient  # noqa: E402

SAMPLES = BACKEND / "scripts" / "samples"
SLEEP_SECONDS = 3  # ~20 req/min max, well under the 60/min limit

# ------------------------------------------------------------------ prompts

CHAT_SYSTEM = """You extract bakery order drafts from WhatsApp conversations.
The conversation may be given as pasted text OR as a screenshot (image).
Lines/messages authored by "Seller" are the seller; all others are the customer.

Return ONLY a JSON object with exactly these keys:
{
  "customer": string,             // customer name/alias only, never a phone number
  "pickupDate": string | null,    // ISO date (YYYY-MM-DD) if a pickup/delivery date is mentioned, else null
  "pickupSlot": string,           // pickup slot or "" if none mentioned
  "items": [                      // ordered items
    {"skuId": string,             // kebab-case id, e.g. "choc-chip-big"
     "name": string,              // product name including [Size] if known, e.g. "Chocolate Chip [Big]"
     "quantity": integer,
     "unitPrice": number,         // price per unit in RM as stated by the seller
     "size": string               // "Big" | "Medium" | "Small" | "" if unknown
    }
  ],
  "paymentStatus": "paid" | "partial" | "unpaid",
  "cuePhrase": string | null      // the literal customer/seller message that signals payment status
}

Payment-status rules (STRICT):
- The SELLER stating a total price is NOT a payment. Never treat it as paid.
- Agreeing a payment METHOD (e.g. "you wanna pay by tng?" "yes", "tng付款吗" "是的") WITHOUT
  confirmation that the transfer happened means UNPAID.
- Only mark "paid" if the customer explicitly confirms having paid/transferred/sent money
  (e.g. "dah bayar", "paid already", "刚刚转了", receipt shared).
- "jap i bayar" / "wait i pay" / "等下给" means the customer WILL pay later: UNPAID.

Language: chats may be English, Malay (BM), Manglish or Chinese (mixed). Items and sizes
may appear in either side's messages; prices are authoritative from the seller's messages
in the conversation. NEVER take a price from a menu image; only from chat messages.
Do NOT compute totals; the calling program computes them."""

RECEIPT_SYSTEM = """You extract expense drafts from shop receipts (Malaysian suppliers).
Return ONLY a JSON object with exactly these keys:
{
  "storeName": string,           // supplier / shop name
  "date": string,                // date as printed on the receipt, e.g. "25/11/2026" or "25 Nov 2026"
  "category": "Ingredients" | "Packaging" | "Utilities",
  "lineItems": [{"name": string, "amount": number}],
  "printedTotal": number | null  // the grand total printed on the receipt, null if unreadable
}
Transcribe line items exactly as printed (name and amount). Do NOT sum anything;
the calling program computes the sum."""

# ------------------------------------------------------------------ answer key
# (name, size, qty, unitPrice) per item + total + paymentStatus per chat file.
# Mapping follows the current file contents: chat_01=Butter Biscoff, chat_02=choc chip,
# chat_03=M&M+Dubai. (The sample files were re-paired after the key was first written.)
ANSWER_KEY = {
    "chat_01": {
        "items": [
            ("Butter Biscoff", "Medium", 1, 23),
        ],
        "total": 23,
        "paymentStatus": "unpaid",
        "cue": "tng agreed, not yet paid",
    },
    "chat_02": {
        "items": [
            ("Chocolate Chip", "Big", 2, 32),
            ("Double Chocolate Soft Cookie", "", 3, 6),
        ],
        "total": 82,
        "paymentStatus": "unpaid",
        "cue": "jap i bayar",
    },
    "chat_03": {
        "items": [
            ("M&M Chocolate Chip", "Small", 1, 10),
            ("Dubai Chewy Cookie", "", 2, 11),
        ],
        "total": 32,
        "paymentStatus": "unpaid",
        "cue": "tng agreed, not yet paid",
    },
}


# ------------------------------------------------------------------ helpers

def mime_for(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def name_matches(expected: str, got: str) -> bool:
    """Fuzzy-ish product-name comparison: lowercase, strip size brackets, keep significant words."""
    def norm(s: str) -> set[str]:
        s = s.lower().replace("[", " ").replace("]", " ")
        drop = {"cookie", "cookies", "the", "size"}
        words = s.replace(",", " ").split()
        return {"choc" if w.startswith("choc") else w for w in words if w not in drop}
    return norm(expected) & norm(got) == norm(expected) or norm(expected) == norm(got)


def build_order_draft(parsed: dict, input_source: str, raw_text: str, stated_total: float | None) -> OrderDraft:
    """Validate with the contract schema; Python recomputes all totals."""
    draft = OrderDraft(
        customer=parsed.get("customer", ""),
        pickupSlot=parsed.get("pickupSlot") or "",
        paymentStatus=parsed.get("paymentStatus", "unpaid"),
        paidAmount=0 if parsed.get("paymentStatus", "unpaid") != "paid" else (parsed.get("total") or 0),
        inputSource=input_source,
        rawProofText=raw_text[:500],
        items=[
            {"skuId": it.get("skuId", ""),
             "name": it.get("name", ""),
             "quantity": it["quantity"],
             "unitPrice": it["unitPrice"]}
            for it in parsed.get("items", [])
        ],
        cuePhrase=parsed.get("cuePhrase"),
        pickupDate=parsed.get("pickupDate"),
    )
    # review reason if seller's stated total differs from Python's recomputed total
    reasons = list(draft.review_reasons or [])
    if stated_total is not None and abs(draft.total - stated_total) > 0.01:
        reasons.append(f"seller stated total RM{stated_total} != computed RM{draft.total}")
    draft.review_reasons = reasons
    return draft


def find_stated_total(text: str) -> float | None:
    """Last 'total ... RMnn' in seller text (simple regex, Python-side check)."""
    import re
    matches = re.findall(r"total\s*(?:=|:)?\s*rm?\s*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
    return float(matches[-1]) if matches else None


# ------------------------------------------------------------------ comparison

def compare_chat(draft: OrderDraft, key: dict) -> list[tuple[str, str, str]]:
    """Per-field rows: (field, expected, actual) with ✓/✗ decided by caller-friendly render."""
    rows: list[tuple[str, str, str]] = []

    def item_row(i: int, field: str, expected, actual, ok: bool):
        rows.append((f"item{i}.{field}", str(expected), f"{'✓' if ok else '✗'} {actual}"))

    got = draft.items
    exp = key["items"]
    for i, (e_name, e_size, e_qty, e_price) in enumerate(exp):
        if i < len(got):
            g = got[i]
            item_row(i, "name", e_name, g.name, name_matches(e_name, g.name))
            item_row(i, "qty", e_qty, g.quantity, g.quantity == e_qty)
            item_row(i, "unitPrice", e_price, g.unit_price, abs(g.unit_price - e_price) < 0.01)
        else:
            item_row(i, "item", f"{e_name} x{e_qty}", "MISSING", False)
    if len(got) > len(exp):
        for j in range(len(exp), len(got)):
            item_row(j, "item", "-", f"EXTRA {got[j].name}", False)
    rows.append(("total", key["total"], f"{'✓' if abs(draft.total - key['total']) < 0.01 else '✗'} {draft.total}"))
    rows.append(("paymentStatus", key["paymentStatus"],
                 f"{'✓' if draft.payment_status == key['paymentStatus'] else '✗'} {draft.payment_status} (cue: {draft.cue_phrase or 'none'})"))
    return rows


def run_chat(client: IlmuClient, path: Path, input_source: str):
    if input_source == "whatsapp_text":
        text = path.read_text(encoding="utf-8", errors="replace")
        images = None
    else:
        text = "Extract the order from this chat screenshot."
        images = [(path.read_bytes(), mime_for(path))]
    stated_total = find_stated_total(text) if input_source == "whatsapp_text" else None
    t0 = time.perf_counter()
    parsed = client.chat_json(CHAT_SYSTEM, text, images=images, model=settings.ilmu_vision_model if images else settings.ilmu_model)
    elapsed = time.perf_counter() - t0
    try:
        draft = build_order_draft(parsed, input_source, text, stated_total)
        valid, errors = True, []
    except Exception as exc:  # ValidationError etc.
        draft, valid, errors = None, False, [str(exc)]
    return parsed, draft, valid, errors, elapsed


def run_receipt(client: IlmuClient, path: Path):
    t0 = time.perf_counter()
    parsed = client.chat_json(
        RECEIPT_SYSTEM, "Extract this receipt.",
        images=[(path.read_bytes(), mime_for(path))],
        model=settings.ilmu_vision_model,
    )
    elapsed = time.perf_counter() - t0
    try:
        draft = ReceiptDraft(
            receiptId=f"#R-TRY-{path.stem}",
            storeName=parsed.get("storeName", ""),
            date=parsed.get("date", ""),
            category=parsed.get("category", "Ingredients"),
            lineItems=[{"name": li["name"], "amount": li["amount"]} for li in parsed.get("lineItems", [])],
        )
        valid, errors = True, []
    except ValidationError as exc:
        draft, valid, errors = None, False, [str(exc)]
    printed = parsed.get("printedTotal")
    return parsed, draft, valid, errors, elapsed, printed


def main() -> int:
    if not settings.ilmu_api_key:
        print("ILMU_API_KEY missing in backend/.env — aborting."); return 1
    client = IlmuClient(
        api_key=settings.ilmu_api_key,
        base_url=settings.ilmu_base_url,
        timeout=settings.ilmu_timeout_seconds,
    )
    all_rows: dict[str, dict[str, list[tuple[str, str, str]]]] = {}

    chat_txt = sorted(SAMPLES.glob("chat_*.txt"))
    chat_img = sorted(p for p in SAMPLES.glob("chat_*.*") if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})
    receipts = sorted(p for p in SAMPLES.glob("receipt_*.*") if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})

    for path in chat_txt:
        print(f"\n=== {path.name} (text) ===")
        parsed, draft, valid, errors, elapsed = run_chat(client, path, "whatsapp_text")
        _report("text", parsed, draft, valid, errors, elapsed, model=settings.ilmu_model)
        all_rows.setdefault(path.stem, {})[f"{path.stem} (text)"] = compare_chat(draft, ANSWER_KEY[path.stem]) if draft else []
        time.sleep(SLEEP_SECONDS)

    for path in chat_img:
        print(f"\n=== {path.name} (image) ===")
        parsed, draft, valid, errors, elapsed = run_chat(client, path, "whatsapp_screenshot")
        _report("image", parsed, draft, valid, errors, elapsed, model=settings.ilmu_vision_model)
        all_rows.setdefault(path.stem, {})[f"{path.stem} (image)"] = compare_chat(draft, ANSWER_KEY[path.stem]) if draft else []
        time.sleep(SLEEP_SECONDS)

    for path in receipts:
        print(f"\n=== {path.name} (receipt) ===")
        parsed, draft, valid, errors, elapsed, printed = run_receipt(client, path)
        _report("receipt", parsed, draft, valid, errors, elapsed, model=settings.ilmu_vision_model)
        if draft:
            match = "✓" if printed is not None and abs(draft.total - printed) < 0.01 else "✗"
            print(f"    item sum RM{draft.total:.2f} vs printed total {printed} {match}")
        time.sleep(SLEEP_SECONDS)

    if not receipts:
        print("\n(no receipt_*.png|jpg samples — skipped)")

    # ------------------------------------------------ ✓/✗ table
    print("\n" + "=" * 70)
    print("ANSWER-KEY COMPARISON (text vs image)")
    print("=" * 70)
    header = f"{'chat':<14}{'field':<22}{'expected':<28}actual"
    for stem in sorted(all_rows):
        for variant in sorted(all_rows[stem]):
            print(f"\n--- {variant} ---")
            print(header)
            for field, expected, actual in all_rows[stem][variant]:
                print(f"{stem:<14}{field:<22}{expected:<28}{actual}")
    return 0


def _report(kind: str, parsed, draft, valid, errors, elapsed, model: str):
    print(f"    input={kind} model={model} latency={elapsed:.2f}s valid={'yes' if valid else 'NO'}")
    if errors:
        for e in errors[:3]:
            print(f"    validation error: {e[:300]}")
    if draft is not None:
        print(f"    parsed: {draft.model_dump_json(by_alias=True)[:600]}")
    else:
        print(f"    raw parsed: {str(parsed)[:400]}")


if __name__ == "__main__":
    raise SystemExit(main())

