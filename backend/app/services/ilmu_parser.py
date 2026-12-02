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
        customer=parsed.get("customer") or "Customer",
        pickup_slot=parsed.get("pickupSlot") or "",
        payment_status=status,
        paid_amount=paid,
        input_source=input_source,
        raw_proof_text=raw_text[:500],
        items=lines,
        cue_phrase=cue,
        pickup_date=parsed.get("pickupDate") or None,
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

RECEIPT_SYSTEM_TEMPLATE = """You extract expense drafts from Malaysian shop receipts
(hardcopy or thermal-printed). The input is either a photo/scan of the receipt or
OCR text transcribed from it.

Ingredients table — map each receipt line's product to ONE of these entries by its
`key` when the shorthand clearly refers to it (keep the receipt's raw text as
`rawName`), and report the quantity in the table's base unit when the receipt states
or implies one:
{ingredients}

Worked examples:
- "TPG GANDUM 1KG" (flour, key flour_g)      -> rawName "TPG GANDUM 1KG", key "flour_g", qty 1000, unit "g"
- "BUTTERCUP 250G" (butter, key butter_g)    -> rawName "BUTTERCUP 250G", key "butter_g", qty 250, unit "g"
- "COKLAT CHIP 500G" (choc, key dark_choc_g) -> rawName "COKLAT CHIP 500G", key "dark_choc_g", qty 500, unit "g"
- "KOTAK 10 PCS" (no match in table)         -> rawName "KOTAK 10 PCS", key "", qty 10, unit "pcs"
- "SUSU TIN" (no size stated)                -> rawName "SUSU TIN", key "", qty null, unit ""
Match on the item, not the brand: "BUTTERCUP", "TERUS/Margarin" and "Anchor butter"
are all butter. If unsure whether a line is an ingredient, set key to "".

Return ONLY a JSON object with exactly these keys:
{{
  "storeName": string,            // supplier/shop name as printed
  "date": string | null,          // date as printed, e.g. "25/11/2026" or "25 Nov 2026"; null if unreadable
  "category": "Inventory" | "Ingredients" | "Packaging" | "Utilities",
              // "Inventory" (buying finished stock to resell) is the normal case
  "lineItems": [
    {{"rawName": string,          // line text exactly as printed
      "key": string,              // ingredient key from the table above, or "" when no match
      "qty": number | null,       // quantity in the table's base unit when stated/implied; else null
      "unit": string,             // "g" | "ml" | "pcs" | "" — the unit used for qty
      "amount": number            // the line's price in RM as printed
    }}
  ],
  "printedTotal": number | null   // grand total printed on the receipt; null if unreadable
}}

Rules (STRICT):
- Transcribe line items exactly as printed: one entry per priced line, never merge lines.
- Skip subtotals, GST/SST, rounding and the grand total line — those are NOT line items.
- qty is the PACKAGE amount in the table's base unit (a "1KG" flour bag is 1000 g),
  not the number of packages.
- Do NOT sum anything; the calling program computes the sum and compares it to
  printedTotal itself.
- language: receipts may be Malay, English or mixed; store names and item text stay
  as printed."""


def build_receipt_system(ingredients: Sequence) -> str:
    def _attr(obj, *names):
        for n in names:
            v = getattr(obj, n, None)
            if v is not None:
                return v
        return None

    if ingredients:
        table = "\n".join(
            f'- key: "{_attr(i, "key", "id")}" | label: "{_attr(i, "label", "name")}"'
            + (f' | aliases: {", ".join(_attr(i, "aliases") or [])}' if _attr(i, "aliases") else "")
            for i in ingredients
        )
    else:
        table = "(empty — no stock table available; set every key to \"\")"
    return RECEIPT_SYSTEM_TEMPLATE.replace("{ingredients}", table)


def build_receipt_draft(
    parsed: dict,
    receipt_id: str,
    ingredients: Sequence = (),
    image_url: str | None = None,
) -> ReceiptDraft:
    """Turn the LLM's fields into a ReceiptDraft. Python normalises line items against
    the stock-item table, sums every amount and compares with the printed total;
    the model's numbers are never trusted for maths.

    v2: `ingredients` is a sequence of StockItem-like rows (attributes used:
    id/key, name/label, aliases). LLM `key` maps to stockItemId; `qty` to quantity.
    The full reseller rework of this parser happens in the next step — this keeps
    the v1 shape working against the v2 schema."""
    def _attr(obj, *names):
        for n in names:
            v = getattr(obj, n, None)
            if v is not None:
                return v
        return None

    ing_by_key = {_attr(i, "key", "id"): i for i in ingredients if _attr(i, "key", "id")}
    reasons: list[str] = []
    lines: list[ReceiptLineItem] = []
    for it in parsed.get("lineItems", []):
        raw = (it.get("rawName") or it.get("name") or "").strip()
        if not raw or not isinstance(it.get("amount"), (int, float)):
            continue  # unparseable line: skip rather than crash the whole draft
        key = (it.get("key") or "").strip()
        matched = ing_by_key.get(key)
        if matched is not None:
            name = _attr(matched, "label", "name") or raw
        elif not ing_by_key:
            name = raw  # no table to normalise against: keep the printed text
        else:
            name = raw
            reasons.append(f"unknown ingredient: {raw}")
        amount = float(it["amount"])
        if amount < 0:
            continue
        qty = it.get("qty")
        qty = float(qty) if isinstance(qty, (int, float)) and qty > 0 else None
        unit_price = round(amount / qty, 2) if qty else None
        lines.append(ReceiptLineItem(name=name, amount=amount,
                                     stock_item_id=_attr(matched, "key", "id") if matched else None,
                                     quantity=qty, unit_price=unit_price))

    if not lines:
        raise IlmuNoItems("receipt parse produced no line items")

    stated = parsed.get("printedTotal")
    stated = float(stated) if isinstance(stated, (int, float)) else None
    total = round(sum(l.amount for l in lines), 2)
    math_verified = True
    if stated is not None and abs(total - stated) > 0.01:
        reasons.append(f"line items sum RM{total:.2f} does not match printed total RM{stated:.2f}")
        math_verified = False
    if stated is None:
        reasons.append("printed total missing or unreadable")
        math_verified = False
    if not (parsed.get("date") or "").strip():
        reasons.append("date missing or unreadable")

    # v2: "Inventory" is the default for supplier receipts (reseller buys finished stock)
    category = parsed.get("category") or "Inventory"
    if category not in ("Ingredients", "Packaging", "Utilities", "Inventory"):
        category = "Inventory"

    return ReceiptDraft(
        receipt_id=receipt_id,
        store_name=(parsed.get("storeName") or "").strip() or "Unknown Supplier",
        date=(parsed.get("date") or "").strip(),
        category=category,
        image_url=image_url,
        line_items=lines,
        receipt_no=(parsed.get("receiptNo") or "").strip() or None,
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
    ingredients: Sequence = (),
    image_url: str | None = None,
) -> ReceiptDraft:
    """RECEIPT_MODE=vision (default): image -> ILMU_VISION_MODEL with JSON mode.
    If the vision parse is invalid or yields no line items, retry once through the
    OCR path (ocr_text -> ILMU_MODEL) before giving up."""
    mode = (settings.receipt_mode or "vision").strip().lower()
    if mode == "ocr":
        return _extract_receipt_via_ocr(client, image_bytes, mime, receipt_id, ingredients, image_url)
    try:
        return _extract_receipt_via_vision(client, image_bytes, mime, receipt_id, ingredients, image_url)
    except (IlmuNoItems, IlmuResponseError):
        return _extract_receipt_via_ocr(client, image_bytes, mime, receipt_id, ingredients, image_url)


def _extract_receipt_via_vision(client, image_bytes, mime, receipt_id, ingredients, image_url):
    parsed = client.chat_json(
        build_receipt_system(ingredients),
        "Extract this receipt.",
        images=[(image_bytes, mime)],
        model=settings.ilmu_vision_model,
    )
    return build_receipt_draft(parsed, receipt_id, ingredients, image_url)


def _extract_receipt_via_ocr(client, image_bytes, mime, receipt_id, ingredients, image_url):
    text = client.ocr_text(image_bytes, mime)
    parsed = client.chat_json(
        build_receipt_system(ingredients),
        f"Extract this receipt from OCR text:\n{text}",
        model=settings.ilmu_model,
    )
    return build_receipt_draft(parsed, receipt_id, ingredients, image_url)
