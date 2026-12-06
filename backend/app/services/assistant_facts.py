# OWNER: Person A
"""Read-only facts for the business assistant (POST /api/assistant/query).

Python computes every number; ILMU only phrases the answer (hard rule: the LLM
never does maths). Period = today / this week (Monday–Sunday, the contract's week
definition) / this month, detected from the question; default this week.

Reuses Person B's calc.py (inventory summary, margins) and dashboard loaders.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Product, Transaction as TxRow
from app.routers.dashboard import _catalog, _stock_items
from app.routers.orders import display_date
from app.services.calc import inventory_summary, sku_margins


def detect_period(question: str) -> str:
    """'today' | 'month' | 'week' from BM/EN/CJK keywords; week is the default."""
    q = question.lower()
    if any(k in q for k in ("today", "hari ini", "今天", "今日")):
        return "today"
    if any(k in q for k in ("month", "bulan", "这个月", "本月")):
        return "month"
    return "week"


def period_window(period: str, today: date | None = None) -> tuple[date, date, str]:
    today = today or date.today()
    if period == "today":
        return today, today, f"today ({display_date(today)})"
    if period == "month":
        next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
        return today.replace(day=1), next_month - timedelta(days=1), \
            f"this month ({today.strftime('%b %Y')})"
    start = today - timedelta(days=today.weekday())
    return start, start + timedelta(days=6), \
        f"this week ({display_date(start)} – {display_date(start + timedelta(days=6))})"


def build_facts(db: Session, question: str, today: date | None = None) -> dict:
    """Compact, JSON-serialisable facts for the question's period. Read-only:
    nothing is written or stored; the endpoint stays stateless."""
    start, end, label = period_window(detect_period(question), today)
    rows = db.scalars(
        select(TxRow).options(joinedload(TxRow.items))
        .where(TxRow.occurred_on.between(start, end))
    ).unique().all()
    sales = [t for t in rows if t.type == "sale"]
    expenses = [t for t in rows if t.type == "expense"]

    now = datetime.now()
    unpaid = []
    for t in sales:
        if t.payment_status == "paid":
            continue
        days = max(0, (now - t.created_at).days) if t.created_at else 0
        unpaid.append({
            "customer": t.counterparty,
            "amount": round(float(t.total_amount) - float(t.paid_amount), 2),
            "daysOutstanding": days,
            "items": t.item_summary,
        })

    qty: dict[str, int] = {}
    for t in sales:
        for i in t.items:
            qty[i.name] = qty.get(i.name, 0) + int(i.quantity)

    inv = inventory_summary(_stock_items(db))
    return {
        "period": label,
        "moneyCollected": round(sum(float(t.paid_amount) for t in sales), 2),
        "unpaidCount": len(unpaid),
        "unpaidTotal": round(sum(u["amount"] for u in unpaid), 2),
        "unpaid": unpaid,
        "expenses": round(sum(float(t.total_amount) for t in expenses), 2),
        "cashAfterExpenses": round(
            sum(float(t.paid_amount) for t in sales)
            - sum(float(t.total_amount) for t in expenses), 2),
        "orderCount": len(sales),
        "topProducts": [{"name": n, "quantity": q}
                        for n, q in sorted(qty.items(), key=lambda kv: -kv[1])[:5]],
        "lowStock": _low_stock_with_cookies(db, inv),
        "totalStockValue": inv.total_stock_value,
        "margins": [{"name": m["name"], "unitPrice": m["unit_price"],
                     "cost": m["estimated_cost"], "grossProfit": m["gross_profit"],
                     "marginPct": m["margin_pct"]}
                    for m in sku_margins(_catalog(db))],
    }


# ---------------------------------------------------------------- template answer
def template_answer(language: str, facts: dict) -> str:
    """Plain answer built straight from the facts — used when ILMU is down or its
    answer fails the number guard. Every figure is copied from the facts."""
    unpaid = "; ".join(
        f"{u['customer']} RM{u['amount']:.2f} ({u['daysOutstanding']}d)" for u in facts["unpaid"]
    ) or "—"
    low = ", ".join(i["name"] for i in facts["lowStock"]) or "—"
    f = facts
    if language == "bm":
        return (f"Ringkasan {f['period']}: duit masuk RM{f['moneyCollected']:.2f}, "
                f"belum bayar RM{f['unpaidTotal']:.2f} ({f['unpaidCount']} pelanggan: {unpaid}), "
                f"belanja RM{f['expenses']:.2f}, tunai selepas belanja RM{f['cashAfterExpenses']:.2f}. "
                f"Stok rendah: {low}.")
    if language == "zh":
        return (f"{f['period']}小结：收款 RM{f['moneyCollected']:.2f}，未收 RM{f['unpaidTotal']:.2f}"
                f"（{f['unpaidCount']} 位顾客：{unpaid}），支出 RM{f['expenses']:.2f}，"
                f"扣除支出后现金 RM{f['cashAfterExpenses']:.2f}。低库存：{low}。")
    return (f"{f['period']} summary: collected RM{f['moneyCollected']:.2f}, "
            f"unpaid RM{f['unpaidTotal']:.2f} ({f['unpaidCount']} customers: {unpaid}), "
            f"expenses RM{f['expenses']:.2f}, cash after expenses RM{f['cashAfterExpenses']:.2f}. "
            f"Low stock: {low}.")

def _low_stock_with_cookies(db: Session, inv) -> list[dict]:
    """Expand low-stock entries into the cookie products that resell each stock
    item (the seller thinks in cookies, not jar sizes). One entry per product;
    entries with no linked product keep the stock-item name."""
    products = db.scalars(select(Product)).all()
    by_stock: dict[str, list[str]] = {}
    for p in products:
        if p.stock_item_id:
            by_stock.setdefault(p.stock_item_id, []).append(p.name)
    out = []
    for s in inv.low_stock:
        names = by_stock.get(s.stock_item_id, [])
        if names:
            out.append({"name": ", ".join(names), "stockQty": s.stock_qty,
                        "reorderAt": s.reorder_at})
        else:
            out.append({"name": s.name, "stockQty": s.stock_qty,
                        "reorderAt": s.reorder_at})
    return out
