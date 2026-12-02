# OWNER: Person B
"""Weekly exports: GET /api/export/csv (cash book) and GET /api/export/pdf
(cash flow + unpaid balances + receipt index).

Week = Monday–Sunday (contract Q10). `weekStart` (ISO date, optional) selects
the week; default = the current week. The CSV is UTF-8 with BOM so Excel opens
BM/Chinese item names correctly. PDF is fpdf2 (pure Python — deploy-safe).
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import Transaction as TxRow
from app.routers.orders import display_date
from fpdf import FPDF

router = APIRouter(prefix="/api/export")

HEADER = ["Transaction ID", "Date", "Type", "Customer / Supplier", "Items / Description", "Category",
          "Total (RM)", "Paid (RM)", "Balance Due (RM)", "Status", "Receipt ID", "Input Method"]
WeekStart = Annotated[date | None, Query(alias="weekStart")]


def _week_bounds(week_start: date | None) -> tuple[date, date]:
    """Monday..Sunday of the chosen week (default: current week)."""
    d = week_start or date.today()
    monday = d - timedelta(days=d.weekday())
    return monday, monday + timedelta(days=6)


def _week_rows(db: Session, week_start: date | None) -> list[TxRow]:
    start, end = _week_bounds(week_start)
    rows = db.scalars(
        select(TxRow).options(joinedload(TxRow.items), joinedload(TxRow.receipt))
        .where(TxRow.occurred_on >= start, TxRow.occurred_on <= end)
        .order_by(TxRow.occurred_on.asc(), TxRow.id.asc())
    ).unique().all()
    return rows


def _week_label(week_start: date | None) -> str:
    start, end = _week_bounds(week_start)
    return f"{display_date(start)}–{display_date(end)}"


@router.get("/csv")
def export_csv(week_start: WeekStart = None, db: Session = Depends(get_db)):
    start, end = _week_bounds(week_start)
    buf = io.StringIO()
    # utf-8-sig BOM (contract change 2 Dec, A approved): Excel detects UTF-8 and
    # renders BM/Chinese text correctly; clients without BOM handling must decode
    # as utf-8-sig (Google Forms / Excel exports get the same treatment on import).
    buf.write("\ufeff")
    w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\n")
    w.writerow(HEADER)
    for t in _week_rows(db, week_start):
        sale = t.type == "sale"
        balance = max(0.0, float(t.total_amount) - float(t.paid_amount)) if sale else 0.0
        w.writerow([t.id, display_date(t.occurred_on), "Sale" if sale else "Expense",
                    t.counterparty, t.item_summary,
                    t.expense_category or "Cookie Sales", f"{float(t.total_amount):.2f}",
                    f"{float(t.paid_amount):.2f}", f"{balance:.2f}",
                    "Needs Review" if t.needs_review else t.payment_status,
                    t.receipt_id or "", t.input_method_label])
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition":
                             f'attachment; filename="kiraje-week-{start.isoformat()}.csv"'})


# ---------------------------------------------------------------- PDF

def _latin(s: str | None) -> str:
    """fpdf2 core fonts are Latin-1; ledger strings carry ×/✓/– (and BM/Chinese
    customer aliases are ASCII aliases by privacy rule). Replace, never drop."""
    if not s:
        return ""
    return (s.replace("×", "x").replace("✓", "OK").replace("✗", "X")
             .replace("–", "-").replace("—", "-").replace("’", "'")
             .encode("latin-1", "replace").decode("latin-1"))


def _pdf(rows: list[TxRow], week_label: str) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()

    pdf.set_font("helvetica", "B", 14)
    pdf.cell(0, 8, _latin("KiraJe Weekly Cash Flow"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 10)
    pdf.cell(0, 6, _latin(f"Week: {week_label} (Mon-Sun)"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, _latin(f"Generated: {datetime.now().strftime('%d %b %Y %H:%M')}"),
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    sales = [t for t in rows if t.type == "sale"]
    expenses = [t for t in rows if t.type == "expense"]
    collected = sum(float(t.paid_amount) for t in sales)
    outstanding = sum(max(0.0, float(t.total_amount) - float(t.paid_amount))
                      for t in sales if t.payment_status != "paid")
    recorded = sum(float(t.total_amount) for t in expenses)

    pdf.set_font("helvetica", "B", 11)
    pdf.cell(0, 7, _latin("Cash Summary"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 10)
    for label, value in [("Money collected", f"RM {collected:.2f}"),
                         ("Outstanding (unpaid orders)", f"RM {outstanding:.2f}"),
                         ("Recorded expenses", f"RM {recorded:.2f}"),
                         ("Cash after expenses", f"RM {collected - recorded:.2f}")]:
        pdf.cell(95, 6, _latin(label))
        pdf.cell(0, 6, _latin(value), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    def table(title: str, txs: list[TxRow]) -> None:
        pdf.set_font("helvetica", "B", 11)
        pdf.cell(0, 7, _latin(title), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("helvetica", "", 9)
        pdf.set_fill_color(235, 235, 235)
        pdf.cell(30, 6, "ID", fill=True)
        pdf.cell(22, 6, "Date", fill=True)
        pdf.cell(55, 6, "Customer / Supplier", fill=True)
        pdf.cell(55, 6, "Items", fill=True)
        pdf.cell(28, 6, "Total (RM)", fill=True, align="R")
        pdf.cell(0, 6, "Status", fill=True, new_x="LMARGIN", new_y="NEXT")
        if not txs:
            pdf.cell(0, 6, "(none this week)", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)
            return
        for t in txs:
            status = "Needs review" if t.needs_review else t.payment_status
            pdf.cell(30, 6, _latin(t.id))
            pdf.cell(22, 6, _latin(display_date(t.occurred_on)))
            pdf.cell(55, 6, _latin(t.counterparty[:32]))
            pdf.cell(55, 6, _latin(t.item_summary[:32]))
            pdf.cell(28, 6, f"{float(t.total_amount):.2f}", align="R")
            pdf.cell(0, 6, _latin(status), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    table("Sales", sales)
    table("Expenses", expenses)
    unpaid = [t for t in sales if t.payment_status != "paid"]
    table("Unpaid Balances", unpaid)

    receipts = [t for t in expenses if t.receipt_id]
    table("Receipt Index", receipts)

    pdf.set_font("helvetica", "I", 8)
    pdf.cell(0, 6, _latin("All figures computed by the app; verify against your records."),
             new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


@router.get("/pdf")
def export_pdf(period: Literal["weekly"] = "weekly", week_start: WeekStart = None,
               db: Session = Depends(get_db)):
    if period != "weekly":  # contract: weekly only
        raise HTTPException(422, "period_must_be_weekly")
    start, _ = _week_bounds(week_start)
    data = _pdf(_week_rows(db, week_start), _week_label(week_start))
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition":
                             f'inline; filename="kiraje-week-{start.isoformat()}.pdf"'})
