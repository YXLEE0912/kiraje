# OWNER: Person A
"""WhatsApp chat -> OrderDraft extraction via ILMU.

One chat-extraction prompt, shared by POST /api/ingest/whatsapp and scripts/try_ilmu.py.
All money maths (line totals, totals, price precedence) happens here in Python;
the LLM only extracts fields. Prices come from the seller's chat messages,
never from a menu image.
"""
from __future__ import annotations

import re
from collections.abc import Sequence

from app.config import settings
from app.schemas import OrderDraft, OrderLineItem
from app.services.ilmu_client import IlmuClient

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
