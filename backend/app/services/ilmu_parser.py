# OWNER: Person A
"""WhatsApp chat -> OrderDraft and receipt image -> ReceiptDraft extraction via ILMU.

One chat-extraction prompt and one receipt-extraction prompt, shared by the ingest
endpoints and scripts/try_ilmu.py. All money maths (line totals, totals, price
precedence, sum-vs-printed-total checks) happens here in Python; the LLM only
extracts fields. Prices come from the seller's chat messages, never a menu image.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date
from difflib import SequenceMatcher

from app.config import settings
from app.schemas import OrderDraft, OrderLineItem, ReceiptDraft, ReceiptLineItem
from app.services.ilmu_client import IlmuClient, IlmuResponseError

_TOTAL_RE = re.compile(r"total\s*(?:=|:)?\s*rm?\s*(\d+(?:\.\d+)?)", re.IGNORECASE)

CHAT_SYSTEM_TEMPLATE = """You extract bakery order drafts from WhatsApp conversations.
The conversation may be given as pasted text, a screenshot (image), or both.
Lines/messages authored by "Seller" are the seller; all others are the customer.

Product catalogue — map each ordered item to one of these entries and return its skuId
and name exactly as listed. If nothing matches, set skuId to "" and keep the name as
written in the chat:
{catalog}

Return ONLY a JSON object with exactly these keys:
{
  "customer": string,             // customer name/alias only, never a phone number
                                  // NEVER use a greeting, interjection, or reply word as the
                                  // name (e.g. "hi", "hiiii", "hello", "hey", "ok", "哈喽", "你好",
                                  // "在吗"). If no actual name/title for the buyer appears in the
                                  // chat (like "Dr X", "Puan Y", "akak", a stated name), use the
                                  // literal string "Customer"
  "pickupDate": string | null,    // ISO date (YYYY-MM-DD) if a pickup/delivery date is mentioned, else null
  "pickupSlot": string,           // pickup slot or "" if none mentioned
  "items": [
    {"skuId": string,             // catalogue skuId, or "" if no match
     "name": string,              // product name including [Size] if known, e.g. "Chocolate Chip [Big]"
     "quantity": integer,
     "unitPrice": number | null,  // seller's price per unit in RM; null ONLY if the seller stated no price
     "size": string               // "Big" | "Medium" | "Small" | "" if unknown
    }
  ],
  "paymentStatus": "paid" | "partial" | "unpaid",
  "paidAmount": number | null,     // amount the customer confirmed paying (partial payments); null otherwise
  "cuePhrase": string | null,      // the literal message that signals payment status
  "sellerStatedTotal": number | null // the order total the seller stated; COPY the number, never compute
}

Payment-status rules (STRICT):
- The SELLER stating a total price is NOT a payment. Never treat it as paid.
- Agreeing a payment METHOD (e.g. "you wanna pay by tng?" "yes", "tng付款吗" "是的") WITHOUT
  confirmation that the transfer happened means UNPAID.
- Only mark "paid" if the customer explicitly confirms having paid/transferred/sent money
  (e.g. "dah bayar", "paid already", "刚刚转了", receipt shared).
- "jap i bayar" / "wait i pay" / "等下给" means the customer WILL pay later: UNPAID.

Price rules: unitPrice comes ONLY from the seller's chat messages — copy the per-unit
price whenever the seller states one. Examples:
- "choc chip - big: 2 RM32 x2=RM64" -> quantity 2, unitPrice 32 (64 is the line total)
- "Butter Biscoff M x1 = RM23" -> quantity 1, unitPrice 23
- "M&m choco chip, small x1 = RM10 / Dubai chewy x2 = RM22" -> item 1: quantity 1,
  unitPrice 10; item 2: quantity 2, unitPrice 11 (RM22 is the LINE total for 2 units —
  divide by the quantity).
Use null ONLY when the seller stated no price at all for that item. If the seller stated
prices for ANY items, read a price for EVERY item — re-read the seller's price message
carefully and divide a line total by its quantity when needed. NEVER take a price
from a menu image; menus are for product names and sizes only.

Language: chats may be English, Malay (BM), Manglish or Chinese (mixed). Items and sizes
may appear in either side's messages.
Do NOT compute totals; the calling program computes them."""


def build_chat_system(products: Sequence) -> str:
    if products:
        catalog = "\n".join(
            f'- {p.sku_id} | name: "{p.name}" | base: {p.base_name} | variant: {p.variant} | price: RM{float(p.unit_price):.2f}'
            for p in products
        )
    else:
        catalog = "(empty — no catalogue available; use the names as written in the chat)"
    return CHAT_SYSTEM_TEMPLATE.replace("{catalog}", catalog)


def find_stated_total(text: str) -> float | None:
    """Last 'total ... RMnn' in the chat text (Python-side, never the LLM)."""
    matches = _TOTAL_RE.findall(text)
    return float(matches[-1]) if matches else None


def extract_order(
    client: IlmuClient,
    raw_text: str | None,
    images: Sequence[tuple[bytes, str]] | None = None,
    products: Sequence = (),
    input_source: str = "whatsapp_text",
) -> OrderDraft:
    parsed = client.chat_json(
        build_chat_system(products),
        raw_text or "Extract the order from this chat screenshot.",
        images=images,
        model=settings.ilmu_vision_model if images else settings.ilmu_model,
    )
    return build_order_draft(parsed, raw_text or "", input_source, products)


_GREETING_RE = re.compile(
    r"^(h+i+|hello+|hey+|hai+|yo+|ok+|okay2|hihi+|haha+|哈喽|你好|在吗|您好)[\s!！~。.,]*$",
    re.IGNORECASE,
)


def _clean_customer_name(raw: str | None) -> str:
    """Greeting/interjection words are never customer names (real-data finding:
    'hiiii' was stored as a customer). Falls back to the generic alias."""
    name = (raw or "").strip()
    if not name or _GREETING_RE.match(name):
        return "Customer"
    # strip a leading greeting + punctuation; if nothing name-like remains → Customer
    stripped = _GREETING_RE.sub("", name).strip(" ,.!?:；，")
    stripped = re.sub(r"^[，,。.\s]+", "", stripped)
    if not stripped or _GREETING_RE.match(stripped):
        return "Customer"
    return name


def _sane_pickup_date(raw: str | None, today: date | None = None) -> date | None:
    """ILMU sometimes hallucinates the year on no-year dates ('7 dec' -> 2024-12-07).
    Roll the date forward by years until it lands within the past 7 / next 120 days;
    if it can't be salvaged, keep it as-is but the trust layer can flag it."""
    if not raw:
        return None
    try:
        d = date.fromisoformat(raw)
    except ValueError:
        return None
    today = today or date.today()
    if (d - today).days < -7:  # more than a week in the past = wrong year
        for _ in range(3):
            d = d.replace(year=d.year + 1)
            if (d - today).days >= -7:
                break
    return d


def build_order_draft(parsed: dict, raw_text: str, input_source: str, products: Sequence) -> OrderDraft:
    """Turn the LLM's fields into an OrderDraft. Python applies price precedence and
    recomputes every total; the model's numbers are never trusted for maths."""
    price_map = {p.sku_id: float(p.unit_price) for p in products}
    reasons: list[str] = []
    lines: list[OrderLineItem] = []

    for it in parsed.get("items", []):
        sku = (it.get("skuId") or "").strip()
        name = it.get("name") or sku
        quoted = it.get("unitPrice")
        quoted = float(quoted) if isinstance(quoted, (int, float)) and quoted > 0 else None
        known = sku in price_map
        # Price precedence: (a) seller's quoted price, (b) catalogue price, (c) none.
        if quoted is not None:
            unit_price = quoted
            if known and abs(quoted - price_map[sku]) > 0.01:
                reasons.append(
                    f"seller price RM{quoted:.2f} for {name} differs from catalogue RM{price_map[sku]:.2f}"
                )
        elif known:
            unit_price = price_map[sku]
        else:
            unit_price = 0.0
            reasons.append(f"price not found for {name}")
        if price_map and not known:
            reasons.append(f"unknown product: {name}")
        lines.append(
            OrderLineItem(sku_id=sku, name=name, quantity=int(it["quantity"]), unit_price=unit_price)
        )

    status = parsed.get("paymentStatus") or "unpaid"
    if status not in ("paid", "partial", "unpaid"):
        status = "unpaid"
    total = round(sum(l.line_total or 0 for l in lines), 2)
    if status == "paid":
        paid = total
    elif status == "partial":
        paid = parsed.get("paidAmount") or 0
    else:
        paid = 0

    # Seller-stated total: regex on the pasted text first (pure Python), else the
    # number the model copied out of the screenshot.
    stated = find_stated_total(raw_text) if raw_text else None
    if stated is None:
        raw_stated = parsed.get("sellerStatedTotal")
        stated = float(raw_stated) if isinstance(raw_stated, (int, float)) else None
    math_verified = True
    if stated is not None and abs(total - stated) > 0.01:
        reasons.append(f"stated total RM{stated:.2f} does not match computed RM{total:.2f}")
        math_verified = False

    cue = parsed.get("cuePhrase")
    return verify_order(OrderDraft(
        customer=_clean_customer_name(parsed.get("customer")),
        pickup_slot=parsed.get("pickupSlot") or "",
        payment_status=status,
        paid_amount=paid,
        input_source=input_source,
        raw_proof_text=raw_text[:500],
        items=lines,
        cue_phrase=cue,
        pickup_date=_sane_pickup_date(parsed.get("pickupDate")),
        detected_cue=f'Detected "{cue}" → marked {status.capitalize()} automatically' if cue else None,
        needs_review=bool(reasons),
        review_reasons=reasons,
        math_verified=math_verified,
    ))


# Person B's trust service; no-op until it exists. Do NOT create trust.py from here.
try:
    from app.services.trust import verify_order  # type: ignore
except ImportError:
    def verify_order(draft: OrderDraft) -> OrderDraft:
        # TODO: app/services/trust.py (Person B) not implemented yet — no-op fallback.
        return draft


# ============================================================== receipt extraction

RECEIPT_SYSTEM_TEMPLATE = """You extract expense drafts from Malaysian supplier
invoices — usually handwritten carbon-copy invoices, sometimes printed. The input is
a photo/scan of the invoice or OCR text transcribed from it.

Stock items the seller buys (context only — return rawName exactly as printed;
the calling program does the matching):
{stock}

Worked examples:
- Letterhead/stamp "BIAH COOKIES & CAKES" -> storeName "BIAH COOKIES & CAKES".
  The business stamp/letterhead is the SUPPLIER. The "M/s" field near the top is the
  BUYER (our seller) — NEVER use it as storeName.
- "No. 01953" -> receiptNo "01953" (the printed invoice number).
- "13/11/2026" -> date "13/11/2026" (DD/MM/YYYY as printed).
- Line "Small | 10 | 8 | 80" -> rawName "Small", quantity 10, unitPrice 8, amount 80.
  Columns: Butir-Butir/Particulars = item name, Kuantiti/Quantity = quantity,
  Harga/Price = unit price, Nilai/Amount = printed line amount.
- "Jumlah Total 371" -> printedTotal 371.
- A line whose item name is crossed out or illegible but has numbers: keep the line
  with its numbers (best-guess rawName, or "") and set "unclear": true. NEVER drop a
  line whose amount is part of the total.

Return ONLY a JSON object with exactly these keys:
{
  "storeName": string,            // supplier business name from the stamp/letterhead
  "receiptNo": string | null,     // printed invoice number, e.g. "01953"; null if absent
  "date": string | null,          // DD/MM/YYYY as printed; null if unreadable
  "lineItems": [
    {"rawName": string,           // item name as printed
     "quantity": number | null,   // Kuantiti column
     "unitPrice": number | null,  // Harga column; null ONLY when that column is empty
     "amount": number,            // Nilai column — the printed line amount
     "unclear": boolean}          // true when the name is crossed out/illegible
  ],
  "printedTotal": number | null   // Jumlah / Total
}

Rules (STRICT):
- storeName is the supplier's business stamp/letterhead, NEVER the "M/s" buyer field.
- Ignore addresses, phone numbers and company registration numbers; never return them.
- One entry per priced line; never merge or drop lines.
- Copy quantity, unitPrice and amount from the invoice columns; do NOT compute them.
  unitPrice is null ONLY when the Harga column is empty for that line.
- Skip subtotal/SST/rounding lines and the grand-total line — those are NOT line items.
- Keep a crossed-out or unclear-name line with its numbers and unclear=true.
- Column headers may be Malay, English or Chinese; keep names and numbers as printed.
- Do NOT sum anything; the calling program computes the sum and compares it to
  printedTotal itself."""


def build_receipt_system(stock_items: Sequence) -> str:
    if stock_items:
        table = "\n".join(
            f'- {sid} | name: "{name}" | aliases: {", ".join(aliases)}'
            for sid, name, aliases in _stock_labels(stock_items)
        )
    else:
        table = "(empty — no stock items known; no name can be matched)"
    return RECEIPT_SYSTEM_TEMPLATE.replace("{stock}", table)


def _stock_labels(stock_items: Sequence) -> list[tuple[str, str, list[str]]]:
    out = []
    for s in stock_items:
        sid, name = getattr(s, "id", None), getattr(s, "name", None)
        if not sid or not name:
            continue
        out.append((sid, name, [a for a in (getattr(s, "aliases", None) or []) if a]))
    return out


_DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _fold(name: str) -> str:
    """Case/space/punctuation/plural-insensitive label ("Soft cookies" ~ "Soft Cookie")."""
    n = re.sub(r"[^\w\s]", " ", name.strip().lower())
    n = re.sub(r"\s+", " ", n).strip()
    if n.endswith("s") and not n.endswith("ss"):
        n = n[:-1]
    return n


def _stock_lookup(stock_items: Sequence) -> dict[str, str]:
    """rawName (folded) -> stockItemId, from each item's name + aliases."""
    lookup: dict[str, str] = {}
    for sid, name, aliases in _stock_labels(stock_items):
        for label in (name, *aliases):
            lookup.setdefault(_fold(label), sid)
    return lookup


def _stock_names(stock_items: Sequence) -> dict[str, str]:
    """stockItemId -> display name (for the fuzzy-match review reason)."""
    return {sid: name for sid, name, _ in _stock_labels(stock_items)}


_FUZZY_THRESHOLD = 0.75


def _fuzzy_match(
    raw: str,
    lookup: dict[str, str],
    stock_names: dict[str, str],
    costs: dict[str, float] | None = None,
    unit_price: float | None = None,
) -> tuple[str | None, str | None]:
    """Best difflib match of rawName against every folded name+alias.

    Price-aware (v2, real-data finding): when the line states a unit price and
    candidate costs are known, candidates whose estimated_cost deviates >30%
    from the line price are rejected — "Dubai chew @RM5" must not match
    dubai-chewy (RM8) when RM5-priced items exist. Returns
    (stockItemId, matched_label) — (None, None) below the 0.75 threshold."""
    raw_f = _fold(raw)
    if not raw_f:
        return None, None

    def _cost_ok(sid: str) -> bool:
        if not costs or not unit_price or sid not in costs or costs[sid] <= 0:
            return True
        return abs(costs[sid] - unit_price) / costs[sid] <= 0.30

    # price-aware: if the best name match conflicts with the line's unit price,
    # return None — the seller assigns/splits in the preview. A wrong auto-match
    # silently corrupts stock costs (real case: dubai RM8 ← RM5 lumped line);
    # leaving it unassigned is always safe.
    best_ratio, best_id, best_label = 0.0, None, None
    best_ok = False
    for label, sid in lookup.items():
        ratio = SequenceMatcher(None, raw_f, label).ratio()
        if ratio > best_ratio:
            best_ratio, best_id, best_label = ratio, sid, label
            best_ok = _cost_ok(sid)
    if best_ratio >= _FUZZY_THRESHOLD:
        if best_ok:
            return best_id, stock_names.get(best_id, best_id)
        return None, None  # name matched but price disagrees — flag for the seller
    return None, None


def _date_sanity(s: str, today: date | None = None) -> tuple[str | None, str | None]:
    """Parsed DD/MM/YYYY date (display form) -> (suggestedDate, review reason) when it
    sits more than 1 year in the past or future. suggestedDate swaps in the current
    year, but only when that lands within the last 12 months; else None."""
    m = _DATE_RE.match(s)
    if not m:
        return None, None
    d, month, y = int(m[1]), int(m[2]), int(m[3])
    try:
        parsed = date(y, month, d)
    except ValueError:  # e.g. 31/02 — keep as printed, nothing to suggest
        return None, None
    today = today or date.today()
    if abs((parsed - today).days) <= 366:
        return None, None
    suggested = None
    try:
        with_current_year = date(today.year, month, d)
        if 0 <= (today - with_current_year).days <= 366:  # only swaps that already happened
            suggested = f"{d} {_MONTHS[month - 1]} {today.year}"
    except ValueError:
        pass
    return suggested, f"check date: {s} looks unlikely"


def _display_date(s: str) -> str:
    """DD/MM/YYYY as printed -> "13 Nov 2026" display string; anything else passes through."""
    m = _DATE_RE.match(s)
    if m:
        d, month, y = int(m[1]), int(m[2]), int(m[3])
        if 1 <= month <= 12 and 1 <= d <= 31:
            return f"{d} {_MONTHS[month - 1]} {y}"
    return s


def build_receipt_draft(
    parsed: dict,
    receipt_id: str,
    stock_items: Sequence = (),
    image_url: str | None = None,
) -> ReceiptDraft:
    """Turn the LLM's fields into a ReceiptDraft. quantity / unitPrice / amount always
    come from the invoice itself (never derived from the catalogue); Python matches
    rawName -> stockItemId by name + aliases, checks every line's qty × price = amount
    and the sum of amounts against the printed total. The model's numbers are never
    trusted for maths."""
    lookup = _stock_lookup(stock_items)
    stock_names = _stock_names(stock_items)
    costs = {getattr(s, "id", None): float(s.estimated_cost or 0)
             for s in stock_items if getattr(s, "id", None)}
    has_catalog = bool(lookup)
    reasons: list[str] = []
    lines: list[ReceiptLineItem] = []

    for n, it in enumerate(parsed.get("lineItems", []), start=1):
        raw = (it.get("rawName") or it.get("name") or "").strip()
        amount = it.get("amount")
        if not isinstance(amount, (int, float)) or float(amount) < 0:
            continue  # unparseable line (no price): skip rather than crash the whole draft
        amount = float(amount)

        # (a) unit price straight from the invoice, (b) amount / qty fallback (flagged).
        unit_price = it.get("unitPrice")
        if isinstance(unit_price, (int, float)) and unit_price > 0:
            unit_price = float(unit_price)
        else:
            unit_price = None
        qty = it.get("quantity")
        qty = float(qty) if isinstance(qty, (int, float)) and qty > 0 else None

        if it.get("unclear") is True:
            reasons.append(f"unclear item name on line {n}")
        elif not raw:
            reasons.append(f"unreadable item name on line {n}")

        if qty is not None and unit_price is not None and abs(qty * unit_price - amount) > 0.01:
            reasons.append(
                f"line {n}: quantity × unitPrice RM{qty * unit_price:.2f} "
                f"does not match printed amount RM{amount:.2f}"
            )
        if unit_price is None:
            if qty:
                unit_price = round(amount / qty, 2)
                reasons.append(f"unit price missing on line {n}; derived RM{unit_price:.2f} = amount ÷ quantity")
            else:
                reasons.append(f"unit price and quantity missing on line {n}")

        # stockItemId is the only catalogue-dependent field; name stays as printed.
        # An unclear name is flagged as unclear only — not also as "unknown item".
        # No exact match -> difflib against every name+alias (>= 0.75 matches, flagged).
        stock_id = None if it.get("unclear") is True else (lookup.get(_fold(raw)) if raw else None)
        fuzzy_reason = None
        if raw and stock_id is None and has_catalog and it.get("unclear") is not True:
            stock_id, matched_name = _fuzzy_match(raw, lookup, stock_names,
                                                  costs=costs, unit_price=unit_price)
            if stock_id is not None:
                fuzzy_reason = f"matched '{raw}' to {matched_name}, please confirm"
            else:
                reasons.append(f"unknown item: {raw}")
        if fuzzy_reason:
            reasons.append(fuzzy_reason)

        lines.append(ReceiptLineItem(name=raw, amount=amount,
                                     stock_item_id=stock_id, quantity=qty, unit_price=unit_price))

    if not lines:
        raise IlmuNoItems("receipt parse produced no line items")

    stated = parsed.get("printedTotal")
    stated = float(stated) if isinstance(stated, (int, float)) else None
    total = round(sum(l.amount for l in lines), 2)
    math_verified = True
    computed_total: float | None = None
    if stated is not None and abs(total - stated) > 0.01:
        reasons.append(f"line items sum RM{total:.2f} does not match printed total RM{stated:.2f}")
        math_verified = False
        computed_total = total  # offered so the frontend can suggest "use RM<sum>?"
    if stated is None:
        reasons.append("printed total missing or unreadable")
        math_verified = False
    suggested_date: str | None = None
    if not (parsed.get("date") or "").strip():
        reasons.append("date missing or unreadable")
    else:
        suggested_date, date_reason = _date_sanity((parsed.get("date") or "").strip())
        if date_reason:
            reasons.append(date_reason)

    # v2: "Inventory" is the default for supplier receipts (reseller buys finished stock)
    category = parsed.get("category") or "Inventory"
    if category not in ("Ingredients", "Packaging", "Utilities", "Inventory"):
        category = "Inventory"

    return ReceiptDraft(
        receipt_id=receipt_id,
        store_name=(parsed.get("storeName") or "").strip() or "Unknown Supplier",
        date=_display_date((parsed.get("date") or "").strip()),
        category=category,
        image_url=image_url,
        line_items=lines,
        receipt_no=(parsed.get("receiptNo") or "").strip() or None,
        suggested_date=suggested_date,
        computed_total=computed_total,
        needs_review=bool(reasons),
        review_reasons=reasons,
        math_verified=math_verified,
    )


class IlmuNoItems(ValueError):
    """Extraction succeeded but produced no usable line items (triggers the OCR fallback)."""


def extract_receipt(
    client: IlmuClient,
    image_bytes: bytes,
    mime: str,
    receipt_id: str,
    stock_items: Sequence = (),
    image_url: str | None = None,
) -> ReceiptDraft:
    """RECEIPT_MODE=vision (default): image -> ILMU_VISION_MODEL with JSON mode.
    If the vision parse is invalid or yields no line items, retry once through the
    OCR path (ocr_text -> ILMU_MODEL) before giving up."""
    mode = (settings.receipt_mode or "vision").strip().lower()
    if mode == "ocr":
        return _extract_receipt_via_ocr(client, image_bytes, mime, receipt_id, stock_items, image_url)
    try:
        return _extract_receipt_via_vision(client, image_bytes, mime, receipt_id, stock_items, image_url)
    except (IlmuNoItems, IlmuResponseError):
        return _extract_receipt_via_ocr(client, image_bytes, mime, receipt_id, stock_items, image_url)


def _extract_receipt_via_vision(client, image_bytes, mime, receipt_id, stock_items, image_url):
    parsed = client.chat_json(
        build_receipt_system(stock_items),
        "Extract this receipt.",
        images=[(image_bytes, mime)],
        model=settings.ilmu_vision_model,
    )
    return build_receipt_draft(parsed, receipt_id, stock_items, image_url)


def _extract_receipt_via_ocr(client, image_bytes, mime, receipt_id, stock_items, image_url):
    text = client.ocr_text(image_bytes, mime)
    parsed = client.chat_json(
        build_receipt_system(stock_items),
        f"Extract this receipt from OCR text:\n{text}",
        model=settings.ilmu_model,
    )
    return build_receipt_draft(parsed, receipt_id, stock_items, image_url)
