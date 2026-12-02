"""ILMU extraction smoke test on real (anonymised) chats & receipts. OWNER: Person A.

Usage: .venv/Scripts/python.exe scripts/try_ilmu.py
Reads config from backend/.env. Sleeps between calls to stay well under 60 req/min.
"""
from __future__ import annotations

import mimetypes
import sys
import time
from collections.abc import Sequence
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from pydantic import ValidationError  # noqa: E402
from app.schemas import OrderDraft, ReceiptDraft  # noqa: E402
from app.services.ilmu_client import IlmuClient  # noqa: E402
from app.services.ilmu_parser import build_chat_system  # noqa: E402
from app.services.ilmu_parser import build_receipt_draft as _receipt_build  # noqa: E402
from app.services.ilmu_parser import build_receipt_system  # noqa: E402
from app.services.ilmu_parser import build_order_draft as _parser_build  # noqa: E402

SAMPLES = BACKEND / "scripts" / "samples"
SLEEP_SECONDS = 3  # ~20 req/min max, well under the 60/min limit

# ------------------------------------------------------------------ answer keys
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

# receipt_01.jpg (BIAH COOKIES & CAKES invoice, v2 reseller stock). Line 5's item
# name is crossed out on the original: flagged unclear, numbers kept.
RECEIPT_ANSWER_KEY = {
    "supplier": "BIAH COOKIES & CAKES",
    "receiptNo": "01953",
    "date": "13/11/2026",
    "lines": [
        ("Small", 10, 8, 80),
        ("Medium", 4, 18, 72),
        ("Large", 3, 27, 81),
        ("Soft cookies", 6, 4, 24),
        ("", 18, 5, 90),   # crossed-out name: unclear flag expected, numbers kept
        ("Dubai chewy", 3, 8, 24),
    ],
    "printedTotal": 371,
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
    e, g = norm(expected), norm(got)
    # tolerate 1 OCR typo per name (e.g. "biscott" vs "biscoff")
    return e <= g or (len(e - g) == 1 and any(_close(w, g) for w in e - g))


def _close(word: str, candidates: set[str]) -> bool:
    for c in candidates:
        if abs(len(c) - len(word)) <= 1 and _lev(word, c) <= 2:
            return True
    return False


def _lev(a: str, b: str) -> int:
    if not a or not b:
        return len(a) + len(b)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def build_order_draft(parsed: dict, input_source: str, raw_text: str, stated_total: float | None) -> OrderDraft:
    """Delegate to the parser's shared builder (catalogue-less smoke test)."""
    return _parser_build(parsed, raw_text, input_source, products=())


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
    t0 = time.perf_counter()
    parsed = client.chat_json(build_chat_system([]), text, images=images,
                              model=settings.ilmu_vision_model if images else settings.ilmu_model)
    elapsed = time.perf_counter() - t0
    try:
        draft = build_order_draft(parsed, input_source, text, None)
        valid, errors = True, []
    except Exception as exc:  # ValidationError etc.
        draft, valid, errors = None, False, [str(exc)]
    return parsed, draft, valid, errors, elapsed


def run_receipt(client: IlmuClient, path: Path, stock_items: Sequence) -> ReceiptDraft | None:
    """One vision extraction pass against `path` with the given stock items."""
    t0 = time.perf_counter()
    image = path.read_bytes()
    try:
        parsed = client.chat_json(
            build_receipt_system(stock_items), "Extract this receipt.",
            images=[(image, mime_for(path))],
            model=settings.ilmu_vision_model,
        )
        draft = _receipt_build(parsed, f"#R-TRY-{path.stem}", stock_items)
    except (ValidationError, Exception) as exc:  # IlmuNoItems etc.
        print(f"    extraction failed: {str(exc)[:300]}")
        return None
    elapsed = time.perf_counter() - t0
    print(f"    model={settings.ilmu_vision_model} latency={elapsed:.2f}s "
          f"item sum RM{draft.total:.2f} mathVerified={draft.math_verified} needsReview={draft.needs_review}")
    for reason in draft.review_reasons:
        print(f"    review: {reason}")
    return draft


def compare_receipt(draft: ReceiptDraft, seeded: bool) -> list[tuple[str, str, str]]:
    """Per-field ✓/✗ rows against RECEIPT_ANSWER_KEY (receipt_01)."""
    key = RECEIPT_ANSWER_KEY
    rows: list[tuple[str, str, str]] = []

    def ok(field, expected, actual, match) -> None:
        rows.append((field, str(expected), f"{'✓' if match else '✗'} {actual}"))

    ok("supplier", key["supplier"], draft.store_name,
       draft.store_name.strip().upper() == key["supplier"])
    ok("receiptNo", key["receiptNo"], draft.receipt_no, draft.receipt_no == key["receiptNo"])
    ok("date", key["date"], draft.date,
       draft.date.replace(" ", "/") == key["date"] or draft.date == "13 Nov 2026")
    for i, (e_name, e_qty, e_price, e_amount) in enumerate(key["lines"]):
        if i >= len(draft.line_items):
            rows.append((f"line{i+1}", f"{e_name} {e_qty}×{e_price}={e_amount}", "✗ MISSING"))
            continue
        li = draft.line_items[i]
        exp_id = RECEIPT_STOCK_IDS[i] if seeded and e_name else None
        ok(f"line{i+1}.name", e_name or "(unclear)", li.name,
           _name_ok(e_name, li.name))
        ok(f"line{i+1}.qty", e_qty, li.quantity, li.quantity == e_qty)
        ok(f"line{i+1}.unitPrice", e_price, li.unit_price, abs((li.unit_price or 0) - e_price) < 0.01)
        ok(f"line{i+1}.amount", e_amount, li.amount, abs(li.amount - e_amount) < 0.01)
        ok(f"line{i+1}.stockItemId", exp_id or "None", li.stock_item_id,
           li.stock_item_id == exp_id)
    ok("lineCount", len(key["lines"]), len(draft.line_items),
       len(draft.line_items) == len(key["lines"]))
    ok("printedTotal", key["printedTotal"], draft.total, draft.total == key["printedTotal"])
    return rows


def _name_ok(expected: str, got: str) -> bool:
    if not expected:
        return True  # crossed-out line: any best-guess name is fine, it's flagged unclear
    e, g = _fold_name(expected), _fold_name(got)
    return e == g or (len(e - g) <= 1 and any(_close(w, g) for w in e - g))


def _fold_name(s: str) -> set[str]:
    s = s.lower().replace("[", " ").replace("]", " ")
    return set(s.replace(",", " ").split()) - {"cookies", "cookie"}


# The five seeded v2 stock items (same aliases as app/stubs.py STOCK_ITEMS).
RECEIPT_STOCK_IDS = ["jar-small", "jar-medium", "jar-large", "soft-cookie", None, "dubai-chewy"]


class _StockRow:
    """Minimal StockItem stand-in for build_receipt_system/draft (id, name, aliases)."""

    def __init__(self, id: str, name: str, aliases: list[str]):
        self.id, self.name, self.aliases = id, name, aliases


def _seeded_stock() -> list[_StockRow]:
    return [
        _StockRow("jar-small", "Jar Small", ["Small", "S", "Sm"]),
        _StockRow("jar-medium", "Jar Medium", ["Medium", "M", "Med"]),
        _StockRow("jar-large", "Jar Large", ["Large", "Big", "L", "B"]),
        _StockRow("soft-cookie", "Soft Cookie", ["Soft", "Soft Cookie", "Soft Cookies", "SC"]),
        _StockRow("dubai-chewy", "Dubai Chewy", ["Dubai", "Dubai Chewy", "Dubai Chwey"]),
    ]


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
        print(f"\n=== {path.name} (receipt, empty catalogue) ===")
        draft_empty = run_receipt(client, path, ())
        time.sleep(SLEEP_SECONDS)
        print(f"\n=== {path.name} (receipt, five stock items seeded) ===")
        draft_seeded = run_receipt(client, path, _seeded_stock())
        time.sleep(SLEEP_SECONDS)
        if draft_empty:
            all_rows.setdefault(path.stem, {})[f"{path.stem} (empty catalogue)"] = \
                compare_receipt(draft_empty, seeded=False)
        if draft_seeded:
            all_rows.setdefault(path.stem, {})[f"{path.stem} (seeded catalogue)"] = \
                compare_receipt(draft_seeded, seeded=True)

    if not receipts:
        print("\n(no receipt_*.png|jpg samples — skipped)")

    # ------------------------------------------------ ✓/✗ table
    print("\n" + "=" * 70)
    print("ANSWER-KEY COMPARISON (chats: text vs image; receipt: empty vs seeded catalogue)")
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

