# OWNER: Person B
"""Google-Form CSV → CsvBatchDraft parsing for POST /api/ingest/csv.

Expected columns (case-insensitive, from the seller's form export):
  Timestamp | Customer Alias | Cookie SKUs & Sizes | Pickup Slot | Payment Method | Proof Link

Items column format: semicolon-separated "Name [Size] xQTY" pairs
  e.g. "M&M Chocolate Chip [Small] x2; Vanilla Chip [Medium] x1"
Each item is matched to the product catalog (name/variant fuzzy match) so the
draft carries catalog sku_id + unit_price; unmatched items keep qty 1/price 0
and the row is flagged needs_review (trust.py raises it further at save time).
Payment method text drives paymentStatus heuristics: "paid"/"settled" cues →
paid only when the text also proves payment; default unpaid.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime

from app.models import Product
from app.schemas import CsvBatchDraft, CsvBatchOrderRow, OrderLineItem

COL_RE = {
    "timestamp": re.compile(r"timestamp", re.I),
    "customer": re.compile(r"customer|full\s*name", re.I),
    "items": re.compile(r"sku|cookie|items?|order", re.I),
    "pickup": re.compile(r"pickup|slot|meet|delivery", re.I),
    "payment": re.compile(r"payment|tng|touch|method", re.I),
    "proof": re.compile(r"proof|link|receipt", re.I),
}

ITEM_RE = re.compile(r"^(.*?)\s*x\s*(\d+)\s*$", re.I)
SIZE_RE = re.compile(r"\[(big|medium|small|regular)\]", re.I)


def _fold(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip()).lower()


def _header_map(header: list[str]) -> dict[str, int]:
    cols: dict[str, int] = {}
    for i, h in enumerate(header):
        for key, rx in COL_RE.items():
            if key not in cols and rx.search(h or ""):
                cols[key] = i
                break
    return cols


def _match_product(name: str, products: list[Product]) -> tuple[Product | None, str]:
    """Match 'M&M Chocolate Chip [Small]' to a catalog row by base name + variant.
    Returns (product|None, canonical_name)."""
    n = _fold(name)
    size = SIZE_RE.search(name)
    size_s = size.group(1).lower() if size else ""
    best: tuple[float, Product | None] = (0.0, None)
    for p in products:
        base = _fold(p.base_name)
        ratio = _similarity(n.replace(f"[{size_s}]", "").replace("x" + str(0), ""), base)
        # strip qty remnants and price tags before scoring
        score = _similarity(re.sub(r"x\s*\d+$", "", n), base)
        score = max(ratio, score)
        if size_s and _fold(p.variant) == size_s:
            score += 0.25  # size agreement boosts
        if score > best[0]:
            best = (score, p)
    if best[0] >= 0.55 and best[1] is not None:
        return best[1], best[1].name
    return None, name.strip()


def _similarity(a: str, b: str) -> float:
    from difflib import SequenceMatcher

    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _price_of(p: Product | None, name: str) -> float:
    return float(p.unit_price) if p is not None else 0.0


def parse_csv(text: str, products: list[Product]) -> CsvBatchDraft:
    reader = csv.reader(io.StringIO(text))
    rows_raw = [r for r in reader if any(c.strip() for c in r)]
    if not rows_raw:
        return CsvBatchDraft(file_name="orders.csv", rows=[])

    header = rows_raw[0]
    cols = _header_map(header)
    out: list[CsvBatchOrderRow] = []
    seen_names: dict[str, int] = {}

    for i, row in enumerate(rows_raw[1:], 1):
        row = row + [""] * (len(header) - len(row))
        get = lambda key: row[cols[key]].strip() if key in cols and cols[key] < len(row) else ""

        customer_raw = get("customer") or "Customer"
        customer = customer_raw  # already an alias in the converted CSVs
        items_text = get("items")
        if not items_text:
            continue

        line_items: list[OrderLineItem] = []
        unmatched = 0
        for part in re.split(r";|\n", items_text):
            part = part.strip()
            if not part:
                continue
            m = ITEM_RE.match(part)
            label, qty = (m.group(1), int(m.group(2))) if m else (part, 1)
            qty = max(1, qty)
            prod, canonical = _match_product(label, products)
            if prod is None:
                unmatched += 1
            price = _price_of(prod, label)
            # quantity can also be embedded in the label when no 'xN' suffix
            line_items.append(OrderLineItem(
                sku_id=prod.sku_id if prod else "",
                name=canonical,
                quantity=qty,
                unit_price=price,
            ))

        total = round(sum(li.line_total or 0 for li in line_items), 2)
        pay_text = _fold(get("payment"))
        payment_method = get("payment") or "TNG eWallet"
        # form says the METHOD; paid-ness needs a payment-proof cue — default unpaid
        payment_status = "paid" if re.search(r"\b(paid|settled|dah bayar|sudah bayar)\b", pay_text) else "unpaid"
        paid_amount = total if payment_status == "paid" else 0.0

        reasons = [f"unmatched product: {li.name}" for li in line_items if li.sku_id == ""]
        if unmatched:
            reasons.append(f"{unmatched} line(s) not in catalog — verify in preview")

        ts = get("timestamp")
        row_date = None
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                row_date = datetime.strptime(ts[:16], fmt).date()
                break
            except ValueError:
                continue

        out.append(CsvBatchOrderRow(
            id=f"csv-row-{i}",
            customer=customer,
            pickup_slot=get("pickup"),
            payment_method=payment_method,
            payment_status=payment_status,  # type: ignore[arg-type]
            paid_amount=paid_amount,
            items=line_items,
            raw_proof_text=ts or f"row {i}",
            proof_link=get("proof") or None,
            included=True,
            pickup_date=row_date,
            total=total,
            needs_review=bool(reasons),
            review_reasons=reasons,
        ))

    return CsvBatchDraft(file_name="orders.csv", rows=out)
