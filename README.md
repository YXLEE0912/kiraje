<div align="center">

# 🍪 KiraJe

**Snap. Verify. Settle. Track. Grow.**
*Tangkap. Semak. Selesai. Rekod. Maju.*

**WhatsApp orders in, a verified cash book out — and every ringgit is added up by Python, never by the AI.**

![ILMUcode: Jom Bina 2026](https://img.shields.io/badge/ILMUcode-Jom_Bina_2026-722F37)
![Powered by ILMU](https://img.shields.io/badge/AI-ILMU_by_YTL_AI_Labs-2D6A4F)
![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?logo=fastapi&logoColor=white)
![Backend tests](https://img.shields.io/badge/backend_tests-188_passing-2D6A4F)
![Languages](https://img.shields.io/badge/language-BM_%2B_EN-blue)

🎬 Demo Video: **[Demo video link]** · 🌐 Live Demo: **[Live demo link]** · 📊 Pitch Deck: **[Pitch deck link]**

</div>

---

## 😩 The problem

Malaysian home bakers sell over WhatsApp. Behind every "choc chip - medium: 2, jap i bayar" is a mess:

- **Scattered orders** — buried in chat threads, voice-note-length messages and screenshots.
- **Unclear payments** — who paid, who paid half, who needs a nudge?
- **Surprise stock-outs** — you only find out you're out of Medium jars when the customer arrives.
- **Unknown margins** — no clean record of what stock cost versus what it sold for.

## ✅ The solution

KiraJe turns chats, CSV exports and supplier receipts into **one verified cash book**, then answers the three questions a seller asks every day:

| The seller asks | KiraJe answers |
| :--- | :--- |
| **"What do I need to make or pack?"** | **Prep List** — items summed across every order still *Sedang Disediakan* (pending), paid or unpaid. |
| **"What do I need to buy?"** | **Restock List** — stock items at or below their reorder level after completed orders. |
| **"Siapa belum bayar? How much cash do I really have?"** | **Buku Tunai / Dashboard** — money collected, outstanding, recorded expenses and cash after expenses, plus an unpaid list with a one-tap WhatsApp reminder. |

## 🧠 Powered by ILMU (YTL AI Labs)

KiraJe talks to ILMU through its OpenAI-compatible API. ILMU **reads and phrases**; Python **calculates**.

| Where | What ILMU does | Model (defaults in `backend/app/config.py`) |
| :--- | :--- | :--- |
| WhatsApp text and screenshots | Extracts customer, items, quantities and payment cues from messy BM / EN / Manglish | `ilmu-mini-v3.3` (text and vision) |
| Supplier receipts | Reads line items from a photo or PDF; falls back to OCR then extraction if the vision pass fails | `ilmu-mini-v3.3`, OCR fallback `ilmu-vision-v1.3` |
| Business assistant | Words an answer from facts Python already computed | `ilmu-mini-v3.3` |
| **Totals, balances, margins, stock, CSV import** | **Nothing — all deterministic Python** | — |

The extraction prompts tell the model *not* to compute totals; the server recomputes every line total and order total anyway. Extraction and assistant calls are retried with backoff, quota errors are surfaced cleanly, and logs record only the error class and status — never the key, the prompt or the chat content.

## ✨ Features

### Input methods

| Method | How it works |
| :--- | :--- |
| **WhatsApp text** | Paste the message in *Ask & Record*; ILMU extracts a draft order (`POST /api/ingest/whatsapp`). |
| **WhatsApp screenshot** | Upload a PNG / JPEG / WebP / GIF; the vision model reads it. File type is checked by content, not just extension. |
| **Supplier receipt** | Upload a photo or PDF; lines are matched to your stock items (exact match, then fuzzy match that asks you to confirm). |
| **Google Form CSV** | Parsed in Python with no AI call; items are matched to your catalogue. |
| **Edit before you save** | Every draft is an editable card: change the SKU from a dropdown, quantity or price, add or remove lines. Saved records stay editable too. |
| **Ask & Record chat** | Ask "Siapa belum bayar?" or "what should I restock?" — answers are built from your real ledger. |

### 🔄 The order lifecycle

Every sale has **two independent statuses**:

| | Payment status | Fulfilment status |
| :--- | :--- | :--- |
| **Values** | *Dibayar* / *Separuh* / *Belum Bayar* (paid / partial / unpaid) | *Sedang Disediakan* / *Selesai* (pending / completed) |
| **Drives** | Money collected, outstanding, reminders | Prep List, stock, Restock List |

An order can be paid but not yet made, or made but not yet paid — the two never block each other.

```mermaid
flowchart TD
    A["Order saved from WhatsApp, CSV or chat"] --> B{"Already fulfilled walk-in?"}
    B -->|"No, the default"| C["Pending - Sedang Disediakan"]
    B -->|"Yes"| F["Completed - Selesai: stock recounted and deducted"]
    C --> D["Shown in Prep List - stock untouched"]
    D -->|"Seller marks Completed"| F
    F --> G{"stockQty at or below reorderAt?"}
    G -->|"Yes"| H["Item appears in Restock List"]
    G -->|"No"| I["Stock is fine"]
    F -->|"Revert to pending"| C
    F -->|"Delete order"| J["Order removed, stock restored"]
    C -->|"Delete order"| K["Order removed, no stock change"]
```

**Stock moves are exact recounts, not increments.** Each time an order is completed, reverted or deleted, the server recomputes stock from history — opening stock + all receipts − all *completed* sales — instead of adding or subtracting a delta. Repeating the same request, or editing an order, can never deduct twice. Saving a pending order does not touch stock at all.

### 🛡️ Trust

- **Server-side money maths.** `lineTotal = quantity × unitPrice`, order totals, balances and clamped paid amounts are all computed in Python. When the client sends edited items, its totals are ignored.
- **Needs-review flags.** Drafts are never rejected, only flagged: a stated total that doesn't match the computed one, line or paid-amount inconsistencies, same-day duplicates, unknown products, prices off the catalogue, receipt dates that look wrong (with a suggested fix), unmatched receipt lines.
- **Audit trail.** Every seller edit — items, payment, fulfilment, receipt lines — is appended to an audit log and shown on the transaction, alongside a one-line check such as `2 × RM23.00 + 2 × RM6.00 = RM58.00 ✓ Verified`.
- **Privacy by design.** Customers are stored as aliases; the schema has no customer phone, IC or bank-account fields. Uploads are deleted after extraction — only a compressed, grayscale receipt thumbnail (max 800 px, about 25 KB) is kept.
- **A guarded assistant.** Python computes the facts; ILMU only words them. A number guard discards any answer containing a figure that isn't in the facts, and falls back to a Python template answer instead of erroring. Loan, tax and legal questions get a disclaimer rather than advice, and loan questions also get a TEKUN link.

### 🌏 Bilingual

Switch **EN / BM** (and light / dark) from the sidebar; the choice is remembered in the browser. The assistant replies in the language of the question.

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI["React 19 SPA: Dashboard, Ask and Record, Cash Book"] --> CTX["SuaraKiraContext: single app state"]
        CTX --> API["src/services/api.js: the only HTTP layer"]
    end
    API -->|"JSON, camelCase"| R["FastAPI routers"]
    R --> S["Pydantic schemas: the contract and the money maths"]
    S --> DB[("SQLite via SQLAlchemy 2.0")]
    R --> SV["Services: trust checks, calc, CSV import"]
    SV -->|"extraction and phrasing only"| ILMU["ILMU API"]
```

- **Contract-first.** [`backend/CONTRACT.md`](backend/CONTRACT.md) and `backend/app/schemas.py` are the source of truth; JSON keys match `src/types/finance.ts` exactly.
- **No mock fallbacks.** The frontend talks only to the real backend through `src/services/api.js`. If the API is down you get an error banner with a Retry button — never fake data.
- **Additive-only API changes.** New fields are added, never renamed or removed — the fulfilment lifecycle shipped as the new optional `fulfillmentStatus` field.

## 🧰 Tech stack

| Layer | Tools |
| :--- | :--- |
| Frontend | React 19, TypeScript, Vite 8, Tailwind CSS v4, `motion`, `lucide-react` |
| Backend | Python, FastAPI, Pydantic v2, SQLAlchemy 2.0, SQLite (WAL mode) |
| AI | ILMU API via the official `openai` SDK (OpenAI-compatible endpoint) |
| Documents | Pillow (receipt thumbnails), fpdf2 (weekly PDF report) |
| Quality | pytest (188 tests), `tsc --noEmit` |
| Deploy | Railway for the backend, one replica with a volume — see [`backend/DEPLOY.md`](backend/DEPLOY.md) |

## 🚀 Quick start

**Prerequisites:** Node.js 20+ and Python 3.11+ (Railway pins 3.12 in `backend/.python-version`).

### 1. Backend

<details open>
<summary><b>Windows (PowerShell)</b></summary>

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python seed.py --demo
uvicorn app.main:app --reload --port 8000
```
</details>

<details>
<summary><b>macOS / Linux</b></summary>

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python seed.py --demo
uvicorn app.main:app --reload --port 8000
```
</details>

- **Set your key.** Edit `backend/.env` and replace the `ILMU_API_KEY` placeholder. Variable names in `.env.example`: `ILMU_API_KEY`, `ILMU_BASE_URL`, `ILMU_MODEL`, `ILMU_VISION_MODEL`, `ILMU_OCR_FALLBACK_MODEL`, `ILMU_TIMEOUT_SECONDS`, `DATABASE_URL`, `DATA_DIR`, `FRONTEND_URL`, `RECEIPT_MODE`, plus `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_ACCESS_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID`, which are reserved for the WhatsApp bot (not built yet).
- **Pick a seed.** Run from `backend/`; seeding is idempotent.
  - `python seed.py --demo` — *Demo Home Bakery*: 7 products, 5 stock items, 3 demo orders and 1 supplier receipt. **Use this for judging.**
  - `python seed.py` — the real seller catalogue (17 products, 8 stock items) with an empty ledger.
  - Skip seeding on a fresh database and the API serves built-in stub data instead; those records aren't in the database, so editing them returns `404`.
- **Check it's alive.** Open <http://localhost:8000/health> (a real database query; it also reports whether ILMU is `configured`) and <http://localhost:8000/docs> for the interactive API docs.

### 2. Frontend

```bash
npm install
npm run dev
```

Open <http://localhost:3000>. The app expects the backend on `http://localhost:8000`; point it elsewhere with `VITE_API_URL` (see `.env.example`).

### 3. 🎮 Try the demo flow

With the **demo seed**, the Prep List already holds two pending orders:

| Order id | Customer | Payment | Fulfilment | Note |
| :--- | :--- | :--- | :--- | :--- |
| `TX-2026-1202` | Customer B | Belum Bayar | Sedang Disediakan | 2 × Chocolate Chip [Medium] + 2 × Double Chocolate Soft Cookie = RM58.00 |
| `TX-2026-1203` | Customer C | Belum Bayar | Sedang Disediakan | **Flagged:** stated RM25.00 but the lines compute to RM36.00 |

1. **Dashboard** — the Prep List shows the 3 items to make (Chocolate Chip [Small] × 3, Chocolate Chip [Medium] × 2, Double Chocolate Soft Cookie × 2) and the Restock List shows stock already at or below its reorder level.
2. **Cash Book** — find `TX-2026-1203` and read its needs-review flag, then resolve it. Expand `TX-2026-1202` and use **Mark Paid** — the toast offers a 5-second **Undo**.
3. **Complete an order** — in the same expanded row, flip the fulfilment toggle to *Selesai*. The order leaves the Prep List and the Restock List recounts stock. Flip it back to *Sedang Disediakan* to revert. (Delete asks you to confirm first.)
4. **Import a CSV** — in *Ask & Record* choose **Import CSV** and upload a file with this content:
   ```csv
   Timestamp,Customer Alias,Cookie SKUs & Sizes,Pickup Slot,Payment Method,Proof Link
   2026-12-05 09:00,Customer G,Chocolate Chip [Medium] x1; Dubai Chewy x2,Friday 12PM-3PM,TNG eWallet,
   2026-12-05 09:30,Customer H,Vanilla Chip [Small] x2,Friday 12PM-3PM,Pending Transfer,
   ```
   You get an editable batch preview (Customer G RM47.00, Customer H RM24.00) to confirm and save.
5. **Ask the assistant** — try *"Who has not paid this month?"*. The assistant defaults to the current week when a question names no period, so name one.
6. **Export** — open *Export Report* in the Cash Book: **Export CSV** downloads the weekly cash book from the backend, and **Download PDF** opens the browser's print dialog so you can save the on-screen report as a PDF.
7. **Needs an `ILMU_API_KEY`** — paste a message into *Ask & Record*, for example:
   ```text
   choc chip - medium: 2, DOUBLE CHOCOLATE SOFT COOKIE - 2, total = RM58, jap i bayar
   ```
   [`CONTRACT.md`](backend/CONTRACT.md) documents the expected draft: 2 × RM23.00 + 2 × RM6.00 = RM58.00, marked Unpaid because of the "jap i bayar" cue. Screenshot and receipt uploads need the key too.

> **No ILMU key?** Everything above except step 7 works: dashboard, ledger, CSV import, edits, exports, the fulfilment lifecycle, and the assistant (which falls back to a Python template answer). WhatsApp and receipt extraction return `502 ilmu_extraction_failed`.

## 🧪 Tests

```bash
# from backend/, with the virtual environment active
pytest              # 188 passed

# from the repo root
npm run lint        # tsc --noEmit, passes
```

The backend suite never calls the live ILMU API (it is replaced by a stub in `conftest.py`). It covers:

- **The contract** — every endpoint and every JSON fixture in `backend/tests/fixtures/` validated against the Pydantic schemas.
- **Trust and maths** — line / order / paid-amount checks, duplicate detection, receipt checks, weighted-average stock cost.
- **Ingest** — WhatsApp text and screenshot, receipts, CSV, file-type validation, ILMU client retry and quota handling.
- **The lifecycle** — pending → completed → pending, delete, idempotent repeats, stock recounts.
- **Edits and reads** — seller edits with audit rows, receipt save flow, orders, dashboard and export endpoints, the assistant and its fallback.

There is no frontend test suite.

## 🔌 API at a glance

Full shapes live in [`backend/CONTRACT.md`](backend/CONTRACT.md); live docs at `/docs`.

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Liveness: runs a real DB query, reports ILMU `configured` / `missing` |
| `GET` | `/api/bootstrap` | Everything the SPA loads at start: transactions, seller profile, catalogue, stock, summary |
| `GET` | `/api/summary` | Dashboard KPIs, Prep List (`prep`), Restock / inventory, margins |
| `GET` | `/api/orders` | Sales, newest first; filter by month, payment status, needs-review; paginated |
| `GET` | `/api/receipts` | Receipt-backed expenses, newest first; filter by month and category |
| `POST` | `/api/ingest/whatsapp` | `rawText` and/or `proofImage` → draft order (nothing saved yet) |
| `POST` | `/api/ingest/receipt` | Receipt image or PDF → draft receipt with a thumbnail |
| `POST` | `/api/ingest/csv` | Google Form CSV → batch draft, no AI involved |
| `POST` | `/api/transactions` | Save a confirmed order, CSV batch or receipt; server recomputes totals |
| `PATCH` | `/api/transactions/{tx_id}` | Mark paid, undo, resolve review, edit items / lines, set `fulfillmentStatus` |
| `DELETE` | `/api/transactions/{tx_id}` | Remove a transaction; a completed sale gets its stock back |
| `POST` | `/api/assistant/query` | Grounded Q&A over the ledger (`question`, `language`) |
| `GET` | `/api/export/csv` | Weekly cash-book CSV (`weekStart` optional) |
| `GET` | `/api/export/pdf?period=weekly` | Weekly PDF: cash flow, unpaid balances, receipt index |

## 🛠️ Troubleshooting

- **The app shows an error banner.** The backend isn't reachable — start it (step 1) and press **Retry**. There are no mock fallbacks by design.
- **CORS error.** The backend allows `http://localhost:3000` plus whatever you put in `FRONTEND_URL`. Opening the app via a LAN IP or a deployed URL? Add that exact origin to `FRONTEND_URL`.
- **Port 3000 is busy.** `npx vite --port=3001 --host=0.0.0.0`, and add `http://localhost:3001` to `FRONTEND_URL`.
- **Hot reload not updating.** `vite.config.ts` turns HMR off when `DISABLE_HMR=true` is set in your shell.
- **`npm run clean` fails on Windows PowerShell.** It uses `rm -rf`; run it in Git Bash, or `Remove-Item -Recurse -Force dist`.

## 🗺️ Roadmap

- **Projected stock shortfall before baking** — warn when pending orders would take stock below zero.
- **WhatsApp bot** — orders straight from the chat. The `whatsapp_bot` source type, config variables and a placeholder in the contract are reserved; the webhook isn't built.
- **Pickup-slot planner** — group the Prep List by pickup slot and date.
- **Monthly reports** — exports are weekly only today.
- **Manual stock corrections** — stock changes only through receipts and fulfilment; a `PATCH /api/stock/{stockItemId}` is an open question in the contract.

## 👥 Team

| Name | GitHub | Role |
| :--- | :--- | :--- |
| Tan Wen Jie | [@mosquito-canfly](https://github.com/mosquito-canfly) | Backend |
| [Name] | [@github-handle] | [Role] |
| [Name] | [@github-handle] | [Role] |
| [Name] | [@github-handle] | [Role] |

---

<div align="center">

**Built for ILMUcode: Jom Bina 2026 (YTL AI Labs)** 🇲🇾

</div>
