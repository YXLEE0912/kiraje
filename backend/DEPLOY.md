# Deploying the KiraJe backend to Railway

SQLite lives on a volume, so run **exactly one replica**. More than one would corrupt or split the database.

1. **Create the service.** Railway → New Project → Deploy from GitHub repo → pick this repo.
2. **Root directory.** Service → Settings → Source → *Root Directory* = `backend/`.
   [`railway.json`](railway.json) then supplies the start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`,
   the `/health` healthcheck and `numReplicas: 1`. Python version comes from `.python-version`.
3. **Persistent volume.** Service → Volumes → add a volume mounted at `/data`.
4. **Variables.** Service → Variables:
   - `DATABASE_URL=sqlite:////data/kiraje.db` (four slashes: absolute path)
   - `DATA_DIR=/data`
   - `FRONTEND_URL=https://<your-app>.vercel.app` (comma-separate several origins; `http://localhost:3000` is always allowed)
   - `ILMU_API_KEY`, `ILMU_BASE_URL`, `ILMU_MODEL`, and the `WHATSAPP_*` / `RECEIPT_MODE` values as they become needed. Never commit these.
5. **Replicas.** Settings → Deploy → keep *Replicas* at 1 (do not enable autoscaling).
6. **Generate a public domain.** Settings → Networking → Generate Domain.

## Verify
- `https://<domain>/health` → `{"status":"ok","db":"ok"}` (this runs a real DB query).
- `https://<domain>/docs` → interactive Swagger UI listing every endpoint in [CONTRACT.md](CONTRACT.md).
- From the Vercel site, check the browser console for CORS errors; if present, fix `FRONTEND_URL` (no trailing path).
