# Deploying the KiraJe backend to Railway

> **v2 (reseller model) migration — REQUIRED once, after the v2 deploy.** The live
> SQLite DB still has the v1 tables (`recipes`, `recipe_ingredients`, `ingredients`);
> `create_all` never alters existing tables, so the new `stock_items` table and the
> `products.stock_item_id` column will not appear on their own. After the first v2
> deploy, run once in the Railway shell (service → **Settings → Railway Shell**):
> ```
> python scripts/reset_db.py --recreate --confirm
> ```
> It drops EVERY table and recreates the schema from `app/models.py` — **all rows are
> lost, including products and the seller profile**, so re-seed afterwards. It prints
> the dropped tables and refuses to run without `--confirm`.

Click-by-click guide for the first deploy, using the Railway dashboard only (no CLI).

> **One replica only.** SQLite lives on a volume, so the service must run exactly one
> replica — more would corrupt or split the database. [`railway.json`](railway.json)
> enforces this, plus `/health` as healthcheck (300s timeout) and restart-on-failure.

## A. Create the project

1. Log in at [railway.app](https://railway.app) with the GitHub account that owns this repo.
2. Click **New Project** → **Deploy from GitHub repo**.
3. Pick this repository (KiraJe) from the list. Railway creates a service and starts a
   first build — it will fail or use defaults until the steps below are done; that's fine.

## B. Point the service at `backend/`

4. In the project view, click the service card (not the project name) → **Settings**.
5. **Settings → Source → Root Directory** → click **Edit** → enter `backend` → **Update**.
   The build now uses `backend/requirements.txt`, `backend/railway.json` and
   `backend/.python-version` (3.12).

## C. Attach the volume (do this BEFORE real data is entered)

6. Service → **Settings → Volumes** (or the **Volumes** tab) → **New Volume**.
7. Set **Mount path** to `/data`. Leave the name as offered. **Create**.
   The volume must exist before the real user enters data, otherwise their records land
   on the ephemeral container filesystem and are lost on the next deploy.

## D. Set variables

8. Service → **Variables** tab → **New Variable**. Add every name below (Raw editor is
   fine too — the three-dot menu → **Raw Editor**):

| Name | Example value |
|---|---|
| `DATABASE_URL` | `sqlite:////data/kiraje.db` (four slashes: absolute path) |
| `DATA_DIR` | `/data` |
| `FRONTEND_URL` | `https://<your-app>.vercel.app` (comma-separate several; `http://localhost:3000` is always allowed) |
| `ILMU_API_KEY` | `sk-... (set in dashboard, never commit)` |
| `ILMU_BASE_URL` | `https://api.ilmu.ai/v1` |
| `ILMU_MODEL` | `ilmu-mini-v3.3` |
| `ILMU_VISION_MODEL` | `ilmu-mini-v3.3` |
| `ILMU_OCR_FALLBACK_MODEL` | `ilmu-vision-v1.3` |
| `ILMU_TIMEOUT_SECONDS` | `60` |
| `RECEIPT_MODE` | `vision` |
| `WHATSAPP_VERIFY_TOKEN` | `change-me` |
| `WHATSAPP_ACCESS_TOKEN` | `change-me` |
| `WHATSAPP_PHONE_NUMBER_ID` | `change-me` |

`ILMU_API_KEY` and the `WHATSAPP_*` tokens are secrets — type them into the dashboard,
never commit them to the repo. All other values are safe defaults.
Missing variables fall back to the defaults in [`app/config.py`](app/config.py) except
the ILMU key and WhatsApp tokens, which have no default and must be set.

Railway injects `RAILWAY_GIT_COMMIT_SHA` automatically; `/health` reports it as `version`
so you can prove which commit is live.

## E. Deploy and expose

9. Deploys happen automatically on push to **main**. To deploy manually: service →
   **Settings → Deploy** (or the service's commit list) → **Deploy latest commit**.
10. Service → **Settings → Networking** → **Generate Domain** → confirm. This gives the
    public URL `https://<something>.up.railway.app`.

## F. Verify

11. Open `https://<domain>/health` — expect:
    ```json
    {"status":"ok","db":"ok","version":"<7-char sha>","dbPath":"/data/kiraje.db"}
    ```
    `db:"ok"` is a real DB query, so this also proves the volume mount works.
12. Open `https://<domain>/docs` — Swagger UI listing every endpoint in
    [CONTRACT.md](CONTRACT.md).
13. From the Vercel frontend, check the browser console for CORS errors; if present, fix
    `FRONTEND_URL` (exact origin, no trailing slash or path).

## G. Logs

14. Service → **Deployments** (or **Metrics**) → click the latest deployment → **Logs**
    tab. Live and historical logs are also under the project's **Logs** view.

## H. Redeploy

15. Any push to `main` auto-deploys. To redeploy the same commit: service → **Settings →
    Deploy → Deploy latest commit**, or open the deployment list and click **Redeploy**
    on any entry. Changing a variable also triggers a redeploy.

## Wipe test data before the real user starts

After testing, clear all transactions and receipts (products, stock items and
the seller profile are KEPT) via the Railway shell:

16. Service → **Settings** → **Railway Shell** (or the terminal icon on the service) →
    run:
    ```
    python scripts/reset_db.py --confirm
    ```
    It prints row counts before/after and refuses to run without `--confirm`.
    Locally: `.venv/Scripts/python.exe scripts/reset_db.py --confirm`.
    Full schema rebuild (v2 migration): add `--recreate` — see the note at the top.
