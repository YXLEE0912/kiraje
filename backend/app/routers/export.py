# OWNER: Person B — stub
import csv
import io
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from app import stubs

router = APIRouter(prefix="/api/export")

HEADER = ["Transaction ID", "Date", "Type", "Customer / Supplier", "Items / Description", "Category",
          "Total (RM)", "Paid (RM)", "Balance Due (RM)", "Status", "Receipt ID", "Input Method"]
WeekStart = Annotated[date | None, Query(alias="weekStart")]
# Smallest valid-enough PDF for the skeleton.
_PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")


@router.get("/csv")
def export_csv(week_start: WeekStart = None):
    # STUB — replace: weekly rows only (weekStart default = current week, Monday–Sunday)
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\n")
    w.writerow(HEADER)
    for t in stubs.TRANSACTIONS:
        sale = t.type == "sale"
        w.writerow([t.id, t.date, "Sale" if sale else "Expense", t.counterparty, t.item_summary,
                    t.expense_category or "Cookie Sales", f"{t.total_amount:.2f}", f"{t.paid_amount:.2f}",
                    f"{max(0, t.total_amount - t.paid_amount) if sale else 0:.2f}",
                    "Needs Review" if t.needs_review else t.payment_status, t.receipt_id or "", t.input_method_label])
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="kiraje-week-2026-11-23.csv"'})


@router.get("/pdf")
def export_pdf(period: Literal["weekly"] = "weekly", week_start: WeekStart = None):
    # STUB — replace: real weekly report (cash flow, unpaid balances, receipt index)
    return Response(_PDF, media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="kiraje-week-2026-11-23.pdf"'})
