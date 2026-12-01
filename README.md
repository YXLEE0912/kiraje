<div align="center">

# 🍪 KiraJe — Frontend

**Snap. Verify. Settle. Track. Grow.**

*A cash-basis ledger, daily prep & stock cost tracker, and verified inventory cost receipt organizer built for Malaysian home-based and micro-sellers.*

[![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](#tech-stack)
[![TypeScript](https://img.shields.io/badge/TypeScript-7.0-3178C6?logo=typescript&logoColor=white)](#tech-stack)
[![Vite 8](https://img.shields.io/badge/Vite-8.3-646CFF?logo=vite&logoColor=white)](#tech-stack)
[![Tailwind CSS v4](https://img.shields.io/badge/Tailwind_CSS-v4-06B6D4?logo=tailwindcss&logoColor=white)](#tech-stack)
[![Zero Config Demo](https://img.shields.io/badge/Demo_Mode-100%25_Client--Side-2D6A4F)](#quick-start-under-2-minutes)

</div>

---

## ⚡ Understand KiraJe in 60 Seconds

### The Problem
Home-based micro-sellers (like Malaysian home bakers selling on WhatsApp and Google Forms) lose hours every week to:
- **Messy Manglish/BM orders** (`"choc chip - big: 2, jap i bayar"`) buried in chat threads
- **Unpaid balances** awkward to chase and easy to forget
- **Manual baking prep math** (converting jar & soft-cookie orders into grams of butter, flour, and tubs)
- **Shoebox receipts** that block them from applying for micro-financing (**TEKUN / BSN / AIM**) or filing **LHDN Form B**

### The Solution
**KiraJe** turns chaotic chats, CSV exports, and crumpled receipts into **one verified business cash book**—without forcing sellers to learn accounting jargon.

```
  WhatsApp Text / Screenshot ──┐
  Google Form CSV Export     ──┼──▶  Verify Card (Human-in-the-Loop)  ──▶  Live Cash Book
  Supply Receipt Photo       ──┘         Deterministic Math Check              │
                                                                               ▼
                    ┌──────────────────────────┬───────────────────────────────┴──────────────────────┐
                    ▼                          ▼                                                      ▼
        Tomorrow's Bake Queue        1-Tap WhatsApp Remind &                              Bank-Ready PDF / CSV
         & Pantry Buy Alerts           Mark Paid (5s Undo)                              (Monthly Cash Flow & Annual P&L)
```

> **Hackathon-Ready Out of the Box:** This frontend runs **100% client-side with zero backend or API keys required**. Realistic Malaysian bakery data (*Oven & Crumb Home Bakery*, Shah Alam), sample receipts, and WhatsApp order screenshots are pre-loaded so judges and teammates can test every flow immediately.

---

## 🚀 Quick Start (Under 2 Minutes)

### Prerequisites
- **Node.js** `v20+` recommended (tested on `v24.14.0`)
- **npm** (`v10+`, tested on `v11.9.0`)

### 1. Clone & Install
```bash
git clone <your-repo-url>
cd kiraje
npm install --legacy-peer-deps
```
> *Why `--legacy-peer-deps`?* `package.json` pins `esbuild@^0.25.0`, whereas `vite@8` lists `esbuild@^0.27.0 || ^0.28.0` as an optional peer dependency. Adding `--legacy-peer-deps` resolves this cleanly.

### 2. Start the Development Server
```bash
npm run dev
```

Open your browser at:
- **Local:** [http://localhost:3000](http://localhost:3000)
- **Mobile / Same Wi-Fi (LAN):** Vite runs with `--host=0.0.0.0`, so you can open `http://<your-local-ip>:3000` directly on your phone to test the mobile drawer and responsive layout.

> **No `.env` setup needed for demo mode!** `.env.example` is included only as a reference for future AI Studio / server-side LLM integration.

---

## 📜 Available Scripts

| Command | Script | What It Does |
| :--- | :--- | :--- |
| `npm run dev` | `vite --port=3000 --host=0.0.0.0` | Starts the Vite dev server on port `3000` (accessible on localhost & LAN). |
| `npm run lint` | `tsc --noEmit` | Runs strict TypeScript type-checking without emitting files. |
| `npm run build` | `vite build` | Builds the optimized production bundle into `dist/` and copies `src/assets/` so sample receipt/WhatsApp images resolve in production. |
| `npm run preview` | `vite preview` | Serves the built `dist/` folder locally to verify the production build. |
| `npm run clean` | `rm -rf dist server.js` | Removes build artifacts *(on Windows PowerShell, run in Git Bash or use `Remove-Item -Recurse -Force dist` if needed)*. |

---

## 🎯 3-Minute Hackathon Demo Walkthrough

Want to show judges the full value in 3 minutes? Follow this exact path after running `npm run dev`:

1. **Start on the Business Dashboard (`Dashboard` tab)**
   - Point out the **4 cash-basis cards**: *Money Collected*, *Outstanding / Unpaid*, *Recorded Expenses*, and *Cash After Expenses* (`Money Collected − Recorded Expenses`).
   - Scroll to **Tomorrow's Prep & Restock List**: check off a SKU in the Prep Queue and show how inventory/stock alerts (`Restock +Xg` vs `OK ✓`) are auto-calculated from Friday pickup orders.
   - In **Needs Attention**, click **WhatsApp Remind** to preview the pre-filled polite reminder with DuitNow/TNG details, or click **Mark Paid** to watch the numbers update live—and hit **Undo** on the 5-second toast to show safety!

2. **Switch to `Ask & Record` (`Chat` tab)**
   - **Test Manglish Order Parsing:** Paste or send:
     ```text
     Kak Aina, choc chip - big: 2, dubai chewy: 1, jap i bayar
     ```
     KiraJe detects `"jap i bayar"`, defaults payment status to **Unpaid** for safety, runs deterministic math (`2 × RM32.00 + 1 × RM11.00 = RM75.00 ✓`), and lets you edit before clicking **Save to Cash Book**.
   - **Test 1-Tap Multimodal Demos:** Switch between the composer's 3 modes (**WhatsApp / Text**, **Import CSV**, **Inventory Cost Receipt**) and click **Demo WhatsApp**, **Load Sample Form CSV**, or **Demo Inventory Receipt OCR** to preview batch imports and inventory cost receipt OCR cards.
   - **Test Multilingual Q&A:** Click any starter prompt (or type in English, Bahasa Melayu/Manglish, or Chinese—e.g. *"Siapa belum bayar?"* or *"What documents do I need for TEKUN / LHDN Form B?"*).

3. **Inspect the Audit Trail & Export Reports (`Cash Book` tab)**
   - Filter by **Inventory Cost** or **Needs Review** and expand a row to inspect its trust check, raw proof text, or zoom into the attached image—then resolve any discrepancy inline.
   - Click **Export Report** in the header to toggle between:
     - **Monthly Cash Flow & Receipt Report** (with a 4-per-page grayscale receipt photo grid for **TEKUN / BSN / AIM**)
     - **Annual Business P&L Summary** (FY 2026 numbers-only summary + receipt index for **LHDN Form B**)
   - Try **Download PDF** (clean print stylesheet), **Export CSV**, or **Share to WhatsApp**.

4. **Show Localization & Accessibility (Sidebar / Mobile Header)**
   - Toggle **EN / BM** for instant bilingual UI switching and **Light / Dark** for eye-comfort mode (both persisted in `localStorage`).

---

## 🧩 Architecture & Tech Stack

### Tech Stack
- **UI Framework:** React 19 + TypeScript
- **Build & Dev Server:** Vite 8 (`@vitejs/plugin-react`)
- **Styling:** Tailwind CSS v4 (`@tailwindcss/vite`, custom class-based dark mode)
- **Icons & Motion:** `lucide-react` + `motion` (Framer Motion v12)

### Folder Structure
```text
kiraje/
├── index.html                        # Entry HTML, Google Fonts (Plus Jakarta Sans, JetBrains Mono)
├── vite.config.ts                    # Vite + Tailwind v4 + production asset copy plugin
├── package.json                      # Scripts & dependencies
├── .env.example                      # Optional env template for future server-side AI integration
└── src/
    ├── App.tsx                       # Root shell switching Dashboard / Ask & Record / Cash Book
    ├── main.tsx                      # React DOM entry point
    ├── index.css                     # Tailwind v4 theme tokens, tabular-nums, print PDF styles
    ├── assets/images/                # Sample WhatsApp screenshot & supply receipt JPGs
    ├── types/finance.ts              # Core TypeScript types (Transaction, OrderDraft, ReceiptDraft, etc.)
    ├── i18n/translations.ts          # Full English (EN) & Bahasa Melayu (BM) UI copy
    ├── context/SuaraKiraContext.tsx  # Global app state, undo toast, theme & language persistence
    ├── services/api.js               # Service abstraction layer (parsers, Q&A, summary, CSV export)
    ├── mocks/mockData.js             # Pre-seeded bakery catalog, ledger transactions, & sample CSV
    └── components/
        ├── SidebarLayout.tsx         # Desktop sidebar + mobile drawer + EN/BM & Light/Dark controls
        ├── DashboardTab.tsx          # Cash KPIs, Bake Queue & Ingredient Alerts, Unpaid List, SKU Margins
        ├── ChatTab.tsx               # 3-mode composer (WhatsApp/CSV/Receipt), Verify Cards, & Q&A stream
        ├── LedgerTab.tsx             # Filterable Cash Book, expandable audit trail, inline review resolver
        ├── ExportReportModal.tsx     # Monthly Cash Flow & Annual P&L printable PDF / CSV / WhatsApp modal
        ├── WhatsAppModal.tsx         # Editable payment reminder builder with wa.me link & copy button
        └── Toast.tsx                 # Non-blocking notification bar with 5-second Undo support
```

---

## 🔌 Backend Handoff Guide (Connecting Real AI & DB)

The frontend is intentionally decoupled behind **`src/services/api.js`** so your backend team can plug in a real API (e.g., **FastAPI + SQLite + Gemini / ILMU API**) without rewriting UI components:

| Current Function in `src/services/api.js` | Future Backend Endpoint Idea |
| :--- | :--- |
| `getInitialState()` | `GET /api/bootstrap` (transactions, catalog, seller profile) |
| `parseWhatsAppOrder(rawText, proofImage)` | `POST /api/ingest/whatsapp` (Vision/LLM extraction + SKU matching) |
| `parseOrderCsv(csvText)` | `POST /api/ingest/csv` (Google Form batch validation) |
| `buildReceiptDraft(...)` | `POST /api/ingest/receipt` (OCR receipt line-item & category parser) |
| `askBusinessAssistant(query, transactions)` | `POST /api/assistant/query` (Grounded RAG over live ledger) |

> **Design Principle — Deterministic Trust Layer:** Even when swapping in an LLM backend, keep all subtotal/total arithmetic deterministic in code (`quantity × unitPrice`) and route every parsed draft through the human-in-the-loop Confirmation Cards in `ChatTab.tsx`.

---

## 🛠️ Troubleshooting

- **`npm error code ERESOLVE` (conflicting `esbuild` peer dependency):**
  Run `npm install --legacy-peer-deps` instead of `npm install`.
- **Port `3000` is already in use:**
  Run Vite on another port without editing `package.json`:
  ```bash
  npx vite --port=3001 --host=0.0.0.0
  ```
- **Windows PowerShell error on `npm run clean`:**
  `package.json` uses `rm -rf dist server.js` (POSIX syntax). On Windows, run it inside Git Bash, or use PowerShell:
  ```powershell
  Remove-Item -Recurse -Force dist -ErrorAction SilentlyContinue
  ```
- **Hot Module Replacement (HMR) not updating:**
  Check that `DISABLE_HMR` is not set to `true` in your shell environment (`vite.config.ts` disables HMR when `DISABLE_HMR=true`).
- **Print / PDF layout looks dark in Dark Mode:**
  `src/index.css` includes `@media print` overrides to force crisp black-on-white paper output for bank/tax reports—make sure *"Background graphics"* is toggled if you want subtle borders in your browser's Print-to-PDF dialog.

---

<div align="center">
Built with ❤️ for Malaysian home-based micro-sellers · <strong>KiraJe</strong>
</div>
