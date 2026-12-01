# KiraJe backend

FastAPI + SQLite. API shapes: [CONTRACT.md](CONTRACT.md). Deploy: [DEPLOY.md](DEPLOY.md). Team rules: [CLAUDE.md](CLAUDE.md).
Every endpoint currently returns **stub data** in the contract shape (marked `# STUB — replace`).

## Local setup (Windows, PowerShell)
```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```
Then open <http://localhost:8000/docs> and <http://localhost:8000/health>.

## Tests
```powershell
pytest
```
Tests use a throwaway SQLite file and validate every endpoint and every file in `tests/fixtures/` against `app/schemas.py`.
