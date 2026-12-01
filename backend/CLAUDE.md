# KiraJe Backend

FastAPI + SQLite backend for the KiraJe frontend (React app in the repo root): a cash-basis ledger, baking prep/costing tracker and receipt organizer for Malaysian home bakers.
AI extraction uses the ILMU API. All money calculations are done in Python, never by the LLM.

## Hard rules
- NEVER modify, create, delete or format any file outside backend/. The frontend (repo root, src/, package.json, vite.config.ts, etc.) is owned by another teammate. You may READ src/services/api.js, src/mocks/mockData.js, src/types/finance.ts and README.md to match their data shapes, but never edit them.
- NEVER run git commit, git push, git add, git reset, git checkout, git stash, or any command that changes git state. The developer commits manually.
- Never put secrets in code. Read keys from environment variables; keep backend/.env gitignored and maintain backend/.env.example with placeholder values.
- The LLM never computes totals, sums, balances or margins. It only extracts fields; Python validates and calculates.
- Never invent ILMU API details. If the request format, endpoint or model name is unknown, stop and ask.

## File ownership (two backend developers)
- Person A (this developer): app/models.py, app/schemas.py, app/services/ilmu_*.py, app/routers/ingest.py (whatsapp + receipt), app/routers/assistant.py, app/routers/whatsapp_bot.py, deployment config.
- Person B: seed.py, app/services/trust.py, app/services/calc.py, app/services/csv_import.py, app/routers/ingest_csv.py (POST /api/ingest/csv), app/routers/transactions.py, app/routers/dashboard.py, app/routers/export.py, scripts/benchmark.py.
- Do not edit Person B's files unless explicitly asked. Stubs created for them must be clearly marked "# OWNER: Person B — stub".

## Conventions
- Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, SQLite.
- API JSON keys must match the frontend's TypeScript types in src/types/finance.ts exactly (use a Pydantic camelCase alias generator if the frontend uses camelCase).
- Endpoint names follow the frontend README's backend handoff table.
- Database path comes from DATABASE_URL (default sqlite:///./kiraje.db locally; sqlite:////data/kiraje.db on Railway).
- Personal data: store customer aliases only, never phone numbers, IC or bank account numbers. Delete uploaded images after extraction except compressed receipt thumbnails.
