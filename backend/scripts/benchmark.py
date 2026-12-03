# OWNER: Person B
"""Parser benchmark: runs A's chat parser on anonymised messages against a
hand-labelled answer key and prints % correct per field (Day 4-5 deliverable).

Usage:
    .venv/Scripts/python.exe scripts/benchmark.py                       # default key+samples
    .venv/Scripts/python.exe scripts/benchmark.py --key path.json --samples scripts/samples
    .venv/Scripts/python.exe scripts/benchmark.py --json results.json   # machine-readable dump

Requires ILMU_API_KEY in backend/.env (the parser calls ILMU; money maths here
is Python-only). Sample files: scripts/samples/chat_*.txt (gitignored except
README — rule 8: anonymised only). The answer key file IS committed-safe when
it uses aliases, but keep real customer names out of it.

Answer key format (scripts/samples/answer_key.json):
{
  "chat_01": {                      # key = file stem (chat_01.txt -> "chat_01")
    "customer": "Customer A",       # alias as labelled
    "items": [
      {"name": "Chocolate Chip", "size": "Big", "qty": 2, "unitPrice": 32}
    ],                              # items in the order they appear in the chat
    "total": 82,
    "paymentStatus": "unpaid"       # paid | partial | unpaid
  }
}

Scoring: a field scores 1 when it matches the key (product names fuzzy-matched
with a 1-typo Levenshtein tolerance; prices within 1 sen). Output: accuracy %
per field across all samples + every failing field's expected-vs-actual, so the
Day-4 fix list writes itself.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.schemas import OrderDraft  # noqa: E402
from app.services.ilmu_client import IlmuClient  # noqa: E402
from app.services.ilmu_parser import build_chat_system, build_order_draft  # noqa: E402

DEFAULT_KEY = BACKEND / "scripts" / "samples" / "answer_key.json"
DEFAULT_SAMPLES = BACKEND / "scripts" / "samples"
SLEEP_SECONDS = 3  # stay well under 60 req/min
FIELDS = ["customer", "item_count", "names", "quantities", "prices", "total", "paymentStatus"]


# ------------------------------------------------------------------ matching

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


def _norm_words(s: str) -> set[str]:
    s = s.lower().replace("[", " ").replace("]", " ").replace(",", " ")
    drop = {"cookie", "cookies", "the", "size"}
    return {"choc" if w.startswith("choc") else w for w in s.split() if w not in drop}


def name_matches(expected: str, got: str) -> bool:
    e, g = _norm_words(expected), _norm_words(got)
    if e <= g:
        return True
    return len(e - g) == 1 and any(  # tolerate one OCR/typo word per name
        abs(len(c) - len(w)) <= 1 and _lev(w, c) <= 2 for w in e - g for c in g)


def score_sample(draft: OrderDraft | None, key: dict) -> tuple[dict[str, bool], list[str]]:
    """Per-field booleans + human-readable failure notes for one sample."""
    ok: dict[str, bool] = {}
    notes: list[str] = []
    if draft is None:
        return {f: False for f in FIELDS}, ["parser returned no draft (validation failed)"]

    ok["customer"] = name_matches(key["customer"], draft.customer)
    if not ok["customer"]:
        notes.append(f"customer: expected {key['customer']!r}, got {draft.customer!r}")

    exp_items = key["items"]
    got_items = draft.items
    ok["item_count"] = len(got_items) == len(exp_items)
    if not ok["item_count"]:
        notes.append(f"item count: expected {len(exp_items)}, got {len(got_items)}")

    names_ok = qty_ok = price_ok = True
    for i, exp in enumerate(exp_items):
        g = got_items[i] if i < len(got_items) else None
        if g is None:
            names_ok = qty_ok = price_ok = False
            notes.append(f"item {i + 1} ({exp['name']}): MISSING entirely")
            continue
        if not name_matches(exp["name"], g.name):
            names_ok = False
            notes.append(f"item {i + 1} name: expected {exp['name']!r}, got {g.name!r}")
        if g.quantity != exp["qty"]:
            qty_ok = False
            notes.append(f"item {i + 1} qty: expected {exp['qty']}, got {g.quantity}")
        if abs(g.unit_price - exp["unitPrice"]) >= 0.01:
            price_ok = False
            notes.append(f"item {i + 1} price: expected RM{exp['unitPrice']}, got RM{g.unit_price}")
    if len(got_items) > len(exp_items):
        names_ok = False
        for j in range(len(exp_items), len(got_items)):
            notes.append(f"item {j + 1}: EXTRA {got_items[j].name!r} not in answer key")
    ok["names"], ok["quantities"], ok["prices"] = names_ok, qty_ok, price_ok

    ok["total"] = draft.total is not None and abs(draft.total - key["total"]) < 0.01
    if not ok["total"]:
        notes.append(f"total: expected RM{key['total']}, got RM{draft.total}")
    ok["paymentStatus"] = draft.payment_status == key["paymentStatus"]
    if not ok["paymentStatus"]:
        notes.append(f"paymentStatus: expected {key['paymentStatus']!r}, "
                     f"got {draft.payment_status!r} (cue: {draft.cue_phrase or 'none'})")
    return ok, notes


# ------------------------------------------------------------------ runner

def run_sample(client: IlmuClient, path: Path) -> OrderDraft | None:
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        parsed = client.chat_json(build_chat_system(()), text,
                                  model=settings.ilmu_model)
        return build_order_draft(parsed, text, "whatsapp_text", products=())
    except Exception as exc:  # quota, 502, ValidationError — record as total failure
        print(f"    ! extraction failed: {exc}")
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--key", type=Path, default=DEFAULT_KEY, help="answer key JSON")
    ap.add_argument("--samples", type=Path, default=DEFAULT_SAMPLES, help="samples dir")
    ap.add_argument("--json", type=Path, default=None, help="also dump results to this file")
    args = ap.parse_args()

    if not settings.ilmu_api_key:
        print("ILMU_API_KEY missing in backend/.env — aborting.")
        return 1
    if not args.key.exists():
        print(f"answer key not found: {args.key}\n"
              "Create it from the template in this script's docstring — label each "
              "chat_*.txt by hand first (that's the ground truth).")
        return 1
    key = json.loads(args.key.read_text(encoding="utf-8"))
    samples = sorted(p for p in args.samples.glob("chat_*.txt") if p.stem in key)
    if not samples:
        print(f"no chat_*.txt matching the answer key in {args.samples}")
        return 1

    client = IlmuClient(api_key=settings.ilmu_api_key, base_url=settings.ilmu_base_url,
                        timeout=settings.ilmu_timeout_seconds)

    per_field: dict[str, list[bool]] = {f: [] for f in FIELDS}
    failures: dict[str, list[str]] = {}
    extracted: dict[str, dict] = {}
    timings: list[float] = []

    print(f"Benchmarking {len(samples)} against {args.key.name}\n")
    for path in samples:
        print(f"=== {path.name} ===")
        t0 = time.perf_counter()
        draft = run_sample(client, path)
        timings.append(time.perf_counter() - t0)
        ok, notes = score_sample(draft, key[path.stem])
        for f in FIELDS:
            per_field[f].append(ok[f])
        # record EVERY sample's extraction (pass or fail) — full expected-vs-actual
        # evidence for the report, not just failures
        extracted[path.name] = {
            "expected": key[path.stem].get("customer"),
            "customer": draft.customer if draft else None,
            "items": [f"{i.name} x{i.quantity} @RM{i.unit_price}" for i in (draft.items if draft else [])],
            "total": draft.total if draft else None,
            "paymentStatus": draft.payment_status if draft else None,
        }
        if notes:
            failures[path.name] = notes
            for n in notes:
                print(f"    ✗ {n}")
        else:
            print("    ✓ all fields correct")
        time.sleep(SLEEP_SECONDS)

    n = len(samples)
    print(f"\n{'=' * 46}\nACCURACY PER FIELD ({n} sample(s))\n{'=' * 46}")
    for f in FIELDS:
        pct = 100.0 * sum(per_field[f]) / n if n else 0.0
        mark = "✓" if pct == 100 else ("·" if pct >= 70 else "✗")
        print(f"  {mark} {f:<15}{pct:6.1f}%   ({sum(per_field[f])}/{n})")
    overall = 100.0 * sum(sum(v) for v in per_field.values()) / (len(FIELDS) * n) if n else 0.0
    if timings:
        print(f"\n  overall: {overall:.1f}%   avg latency: {statistics.mean(timings):.1f}s")

    if failures:
        print(f"\nFAILURES ({sum(len(v) for v in failures.values())} field(s) across "
              f"{len(failures)} sample(s)) — fix list for the parser owner:")
        for name, notes in failures.items():
            for note in notes:
                print(f"  {name}: {note}")

    if args.json:
        args.json.write_text(json.dumps({
            "samples": n,
            "perField": {f: {"correct": sum(v), "total": n,
                             "pct": round(100.0 * sum(v) / n, 1) if n else 0.0}
                         for f, v in per_field.items()},
            "overallPct": round(overall, 1),
            "extracted": extracted,
            "failures": failures,
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nresults written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
