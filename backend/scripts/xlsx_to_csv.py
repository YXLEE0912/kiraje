# OWNER: Person B
"""Convert the seller's Google-Form xlsx (per-week order responses) into
anonymised per-week CSVs in the exact shape POST /api/ingest/csv expects.

Usage:
    .venv/Scripts/python.exe scripts/xlsx_to_csv.py "<path to xlsx>"
    -> writes scripts/samples/week1.csv week2.csv week3.csv (gitignored)

Privacy (rule 8): real names/phones/emails/rooms NEVER leave this script.
Customer column = "Customer A/B/C..." assigned per unique name across ALL
weeks. Output goes to scripts/samples/ only — never git add these files.

Technical notes:
- xlsx rows are SPARSE (empty cells omitted) — values are mapped by their
  cell reference (A5, L3, U5...) against the header, never by position.
- The form has one column per (product, size); quantities are merged into
  "Name [Size] xN" pairs; "Other" free-text columns are ignored (their
  content is unchecked, unverifiable data — the seller re-enters those
  rare orders manually during the session).
"""
from __future__ import annotations

import csv
import re
import sys
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

BACKEND = Path(__file__).resolve().parent.parent
OUT_DIR = BACKEND / "scripts" / "samples"
M = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS = {"m": M}

# canonical sku prefix per form-column fragment (match order matters: M&M
# contains "chocolate chip", so check it first)
PRODUCTS = [
    ("m&m chocolate chip", "mm-choc"),
    ("chocolate chip", "choc-chip"),
    ("vanilla chip", "vanilla-chip"),
    ("butter biscoff", "butter-biscoff"),
    ("red velvet", "soft-red-velvet"),
    ("double chocolate", "soft-double-choc"),
    ("matcha", "soft-matcha"),
    ("vanilla -rm", "soft-vanilla"),   # soft-cookie header variant
    ("vanilla", "soft-vanilla"),
    ("dubai chewy", "dubai-chewy"),
]
SIZE_RE = re.compile(r"\[(big|medium|small)\b", re.I)
# skip any column that is an "Other" free-text field
OTHER_RE = re.compile(r"other \(more than", re.I)


def cell_ref(ref: str) -> tuple[int, int]:
    """Cell/row reference -> (row, col), A=1. Handles both 'BC12' and bare
    row numbers ('1' — this workbook omits letters on <row> refs), which
    return col=0. Unparsable -> (0, 0)."""
    if not ref:
        return 0, 0
    m = re.fullmatch(r"([A-Z]+)?(\d+)", ref.strip())
    if not m:
        return 0, 0
    letters, row = m.group(1) or "", int(m.group(2))
    col = 0
    for ch in letters:
        col = col * 26 + (ord(ch) - 64)
    return row, col


def read_xlsx(path: Path) -> dict[str, list[dict[int, str]]]:
    """{sheet_name: [ {col_index: value} per data-row ]} — header row excluded."""
    z = zipfile.ZipFile(path)
    strings = []
    for si in ET.fromstring(z.read("xl/sharedStrings.xml")):
        strings.append("".join(t.text or "" for t in si.iter(f"{{{M}}}t")))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    names = [s.get("name") for s in wb.findall(".//m:sheet", NS)]
    out = {}
    for i, name in enumerate(names, 1):
        if not name.lower().startswith("week"):
            continue
        sheet = ET.fromstring(z.read(f"xl/worksheets/sheet{i}.xml"))
        grid: dict[int, dict[int, str]] = {}
        header_cols = set()
        for r in sheet.findall(".//m:row", NS):
            row_no, cells = None, {}
            for c in r.findall("m:c", NS):
                row_no, col = cell_ref(c.get("r"))
                v = c.find("m:v", NS)
                if v is None:
                    continue
                val = strings[int(v.text)] if c.get("t") == "s" else v.text
                if row_no == 1:
                    header_cols.add(col)
                cells[col] = val
            if row_no and row_no > 1:
                grid[row_no] = cells
        out[name] = [grid[k] for k in sorted(grid)]
        out[f"{name}::header"] = header_cols
        # stash header text per column via a second pass
    # build header text maps
    headers = {}
    for i, name in enumerate(names, 1):
        if not name.lower().startswith("week"):
            continue
        sheet = ET.fromstring(z.read(f"xl/worksheets/sheet{i}.xml"))
        hdr = {}
        header_row = None
        for r in sheet.findall(".//m:row", NS):
            row_no, _ = cell_ref(r.get("r"))
            if row_no == 1:
                header_row = r
                break
        if header_row is None:
            headers[name] = hdr
            continue
        for c in header_row.findall("m:c", NS):
            row_no, col = cell_ref(c.get("r"))
            v = c.find("m:v", NS)
            if v is not None:
                hdr[col] = strings[int(v.text)] if c.get("t") == "s" else v.text
        headers[name] = hdr
    return out, headers


# clean display names per sku fragment (form header text is a menu, not a name)
DISPLAY = {
    "mm-choc": "M&M Chocolate Chip",
    "choc-chip": "Chocolate Chip",
    "vanilla-chip": "Vanilla Chip",
    "butter-biscoff": "Butter Biscoff",
    "soft-red-velvet": "Red Velvet Soft Cookie",
    "soft-double-choc": "Double Chocolate Soft Cookie",
    "soft-matcha": "Matcha Soft Cookie",
    "soft-vanilla": "Vanilla Soft Cookie",
    "dubai-chewy": "Dubai Chewy Cookie",
}

SOFT_FLAVOURS = [("vanilla", "soft-vanilla"), ("red velvet", "soft-red-velvet"),
                 ("matcha", "soft-matcha"), ("double chocolate", "soft-double-choc")]


def column_item(header_text: str, qty: int) -> str | None:
    """Form column header -> 'Name [Size] xN', or None for non-product cols.

    Soft-cookie columns carry a flavour MENU as their header ('Soft Cookie
    1. Vanilla -RM5 ... 4. Double Chocolate- RM6 [Vanilla - RM5]') — the
    trailing bracket tag names which flavour that column counts."""
    h = header_text.lower()
    if OTHER_RE.search(h) or qty <= 0:
        return None
    frag = None
    if "soft cookie" in h:
        brackets = re.findall(r"\[([^\]]+)\]", header_text)
        tag = brackets[-1].lower() if brackets else ""
        for flavour, key in SOFT_FLAVOURS:
            if flavour in tag:
                frag = key
                break
        if frag is None:
            return None  # menu column without a flavour tag — ambiguous, skip
    else:
        for f, key in PRODUCTS:
            if f in h:
                frag = key
                break
    if frag is None:
        return None
    size = SIZE_RE.search(header_text)
    size_s = f" [{size.group(1).title()}]" if size else ""
    return f"{DISPLAY[frag]}{size_s} x{qty}"


def main() -> int:
    if len(sys.argv) < 2:
        print('usage: python scripts/xlsx_to_csv.py "<path to xlsx>"')
        return 1
    src = Path(sys.argv[1])
    if not src.exists():
        print(f"not found: {src}")
        return 1

    sheets, headers = read_xlsx(src)
    OUT_DIR.mkdir(exist_ok=True)

    alias_map: dict[str, str] = {}
    n_customers = 0

    def alias(name: str) -> str:
        nonlocal n_customers
        name = name.strip()
        if not name or name == "-":
            return "Unnamed Customer"
        if name not in alias_map:
            n_customers += 1
            alias_map[name] = f"Customer {chr(ord('A') + (n_customers - 1) % 26)}"
        return alias_map[name]

    written = []
    for week in sorted(k for k in sheets if not k.endswith("::header")):
        hdr = headers[week]
        rows = sheets[week]
        out_rows = []
        for cells in rows:
            name = next((cells[c] for c in sorted(cells) if c in hdr and "full name" in hdr[c].lower()), "")
            items = []
            pickup = payment = proof = ""
            for col, val in cells.items():
                h = hdr.get(col, "")
                hl = h.lower()
                if val is None or not str(val).strip() or str(val).strip() == "-":
                    continue
                if "full name" in hl or "contact" in hl or "email" in hl or "about you" in hl:
                    continue  # identifying columns — never output
                if "kolej" in hl or "blok" in hl:
                    continue  # room/location — identifying
                if "when should we meet" in hl or re.search(r"friday.*pm", str(val), re.I) and not hl:
                    pickup = str(val).strip() if "meet" in hl or "pickup" in hl else pickup
                    if "meet" in hl:
                        pickup = str(val).strip()
                    continue
                if "payment" in hl and "proof" not in hl:
                    payment = str(val).strip()
                    continue
                if "proof" in hl or str(val).startswith("http"):
                    proof = str(val).strip()
                    continue
                if OTHER_RE.search(hl):
                    continue  # free text, unverifiable — seller re-enters manually
                try:
                    qty = int(float(val))
                except ValueError:
                    continue
                item = column_item(h, qty)
                if item:
                    items.append(item)
            if not items:
                continue
            out_rows.append({
                "Timestamp": (lambda v: (datetime(1899, 12, 30) + timedelta(days=float(v))).strftime("%Y-%m-%d %H:%M") if re.fullmatch(r"\d+\.\d+", str(v)) else str(v))(cells.get(1, "")),
                "Customer Alias": alias(name),
                "Cookie SKUs & Sizes": "; ".join(items),
                "Pickup Slot": pickup,
                "Payment Method": payment or "TNG eWallet",
                "Proof Link": proof,
            })
        out = OUT_DIR / f"{week.lower().replace(' ', '')}.csv"
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
            w.writeheader()
            w.writerows(out_rows)
        written.append((out.name, len(out_rows)))

    print(f"{n_customers} unique customers -> Customer A.. (mapping kept in memory only)")
    for name, n in written:
        print(f"  {name}: {n} orders -> {OUT_DIR / name}")
    print("gitignored folder — never git add these files (rule 8)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
