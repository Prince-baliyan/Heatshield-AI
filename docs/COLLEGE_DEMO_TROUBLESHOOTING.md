# HeatShield AI — College Demonstration Troubleshooting Guide

Safe, non-destructive diagnostics for local college presentation environments. Avoid broad process kills (`killall`) or database resets/truncations during a demo.

---

## 1. MySQL Service Unavailable
- **Symptom:** Django fails at startup or `/api/v1/health/` returns `{"database":"error"}` (HTTP `503`), or management commands raise `Can't connect to server on '127.0.0.1' (2002)`.
- **Safe Diagnostics:**
  ```bash
  systemctl status mysql --no-pager
  curl -s http://127.0.0.1:8000/api/v1/health/
  ```
- **Resolution:** Start MySQL (`sudo systemctl start mysql`) and re-run `.venv/bin/python manage.py check` inside `backend/` without dropping or recreating any tables.

---

## 2. Backend Dependency / Environment Error
- **Symptom:** `ModuleNotFoundError: No module named 'django'` / `'MySQLdb'` or `ImproperlyConfigured: DJANGO_SECRET_KEY must be configured...`.
- **Safe Diagnostics:**
  ```bash
  cd backend
  ls -la .venv/bin/python .env .env.example
  .venv/bin/python --version
  .venv/bin/python manage.py check
  ```
- **Resolution:**
  - Always invoke `backend/.venv/bin/python` (or `source .venv/bin/activate`) instead of system `python3`.
  - Ensure `backend/.env` exists (copied from `.env.example` with local `DATABASE_*` values) and `DJANGO_DEBUG=True` for local dev (or set `DJANGO_SECRET_KEY` when `False`). Never print `.env` contents on screen during the presentation.

---

## 3. Port `8000` Already Occupied
- **Symptom:** `runserver 127.0.0.1:8000` reports `Error: That port is already in use.`
- **Safe Diagnostics:** Inspect which specific process owns port `8000` and confirm whether an existing HeatShield backend is already running on the right database:
  ```bash
  ss -tlnp | grep ':8000'
  curl -s http://127.0.0.1:8000/api/v1/health/
  curl -s http://127.0.0.1:8000/api/v1/areas/
  ```
- **Resolution:**
  - If the response matches your expected `heatshield_ai` data, reuse the running server directly.
  - Only stop the *exact* stale PID if it was an old HeatShield backend pointing at `heatshield_ai_e2e`, using targeted `kill <PID>` (never `killall python`), or run Django on an alternate port (`127.0.0.1:8001`) paired with `VITE_API_PROXY_TARGET=http://127.0.0.1:8001`.

---

## 4. Port `5173` Already Occupied
- **Symptom:** `npm run dev` exits with `Port 5173 is already in use` (`strictPort: true` in `frontend/vite.config.ts`).
- **Safe Diagnostics:**
  ```bash
  ss -tlnp | grep ':5173'
  curl -sI http://127.0.0.1:5173/ | head -n 5
  ```
- **Resolution:** If Vite is already serving the workspace on `127.0.0.1:5173`, open it directly; otherwise stop only that exact stale PID (`kill <PID>`) or launch on a separate port (`npx vite --port 5174`).

---

## 5. Frontend Cannot Connect to Backend
- **Symptom:** Browser shows `Network request failed`, `Session unavailable`, or HTTP `403` CSRF failure.
- **Safe Diagnostics:**
  ```bash
  curl -s http://127.0.0.1:8000/api/v1/health/
  curl -s http://127.0.0.1:5173/api/v1/health/
  ```
- **Resolution:**
  - Confirm **both** Django (`:8000`) and Vite (`:5173`) are running, and open `http://127.0.0.1:5173` (matching `localhost`/`127.0.0.1` consistency in `frontend/.env.local` -> `VITE_API_BASE_URL=/api/v1`, `VITE_API_PROXY_TARGET=http://127.0.0.1:8000`).
  - If accessing from `http://localhost:5173` while Django uses `127.0.0.1`, check `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` include the exact browser origin.

---

## 6. Login Failure (`401` / `403` / `429`)
- **Symptom:** Login form stays on `/login` or shows credential/CSRF/throttle error.
- **Safe Diagnostics:**
  ```bash
  cd backend
  .venv/bin/python manage.py shell -c "
  from django.db import connection
  from django.contrib.auth import get_user_model
  with connection.cursor() as c:
      c.execute('SELECT DATABASE()')
      print('DB:', c.fetchone()[0])
  User = get_user_model()
  print('Active users:', list(User.objects.filter(is_active=True).values('username', 'is_staff', 'is_superuser')))
  "
  ```
- **Resolution:**
  - Confirm the terminal running `runserver` connects to `heatshield_ai` (not `heatshield_ai_e2e`) and matches the account you created.
  - On HTTP `429`, `auth_login` allows `5/minute` per client; wait 60 seconds before retrying.
  - On HTTP `403`, refresh `/login` so `GET /api/v1/auth/csrf/` updates your `csrftoken` cookie.

---

## 7. Missing Approved Observations (`readiness_status: NOT_READY` / `0` records)
- **Symptom:** `/app/locations` or `/app/observations` reports `AIR_TEMPERATURE is missing` / `No verified observations are currently available`, or Readiness shows `NOT_READY`.
- **Safe Diagnostics (Read-Only):**
  ```bash
  cd backend
  .venv/bin/python manage.py shell -c "
  from django.db import connection
  from apps.cities.models import Area
  from apps.cities.readiness import compute_area_readiness
  from apps.datasets.models import DataSource, Dataset
  from apps.indicators.models import IndicatorObservation
  with connection.cursor() as c:
      c.execute('SELECT DATABASE()')
      print('DB:', c.fetchone()[0])
  print('Approved sources:', DataSource.objects.filter(approval_status='APPROVED').count())
  print('Active datasets:', Dataset.objects.filter(is_active=True).count())
  print('Observations:', IndicatorObservation.objects.count())
  for a in Area.objects.all():
      print(a.area_name, compute_area_readiness(a))
  "
  ```
- **Resolution:**
  - Verify `runserver` did not inherit `DATABASE_NAME=heatshield_ai_e2e` (`e2e` DB intentionally keeps `0` observations when idle).
  - If `heatshield_ai` lacks approved datasets or coordinates, run `.venv/bin/python manage.py setup_demo_city`, `.venv/bin/python manage.py set_area_representative_point`, and `.venv/bin/python manage.py import_open_meteo --date 2026-06-15`.

---

## 8. `INSUFFICIENT_DATA` Assessment Result
- **Symptom:** Assessment completes (`201`) with `status: INSUFFICIENT_DATA` and `Score unavailable`.
- **Safe Diagnostics:** Read the `warnings` panel on the assessment card or `/app/locations` `readiness_reasons`. Confirm via `curl -s http://127.0.0.1:8000/api/v1/areas/` whether `:8000` is connected to `heatshield_ai` (`18.40 °C` reason) or an empty `heatshield_ai_e2e` database (`AIR_TEMPERATURE is missing.` reason).
- **Common Intended Causes & Honest Fallbacks (Never alter or deactivate real datasets just to force a numeric score):**
  - **Demo scenario `hot_dry`:** Uses `25%` relative humidity, intentionally below `[30, 90]%` to prove boundary rejection. Switch to `standard` (`58.00`) or `hot_humid` (`74.00`) to demonstrate a `SCORED` demo run.
  - **Stored observations with cool-season Open-Meteo archive (`2026-11-20`):** Daily mean `18.40 °C` is below the provisional `[25, 45] °C` bound. Demonstrate this honestly as safe `INSUFFICIENT_DATA` boundary enforcement.
  - **Current mode (`7`-day window) vs Historical mode (`365`-day window):** Switch **Observation window** to `Historical case study` (`365` days); note the engine still selects the single latest active `-period_end`, so when `2026-11-20` (`18.40 °C`) is newest, stored mode continues returning `INSUFFICIENT_DATA` and presenters should switch to `Illustrative demo` (`standard` / `hot_humid`) for scored output.

---

## 9. Empty Assessment History (`/app/assessments`)
- **Symptom:** `No assessments have been recorded` after signing in.
- **Safe Diagnostics:** Check `/app/profile` to see which username/role is currently logged in, and verify `AssessmentRun` ownership via read-only shell count if needed:
  ```bash
  cd backend
  .venv/bin/python manage.py shell -c "
  from apps.assessments.models import AssessmentRun
  from django.db.models import Count
  print(list(AssessmentRun.objects.values('user__username').annotate(total=Count('id'))))
  "
  ```
- **Resolution:** Assessment history is intentionally user-scoped (`request.user`); runs created under Student A or an admin account are hidden (`404`) from Student B. Run one demo assessment on `/app/assessments/new` as the logged-in user and refresh `/app/assessments`.

---

## 10. CSV / Printable HTML Export Failure
- **Symptom:** Clicking **Export CSV** or **Print / PDF Report** fails (`401`, `403`, `404`, or blocked popup).
- **Safe Diagnostics (verify URL routing and session):**
  ```bash
  curl -s -o /dev/null -w "Unauthenticated export status: %{http_code}\n" "http://127.0.0.1:5173/api/v1/assessments/1/export/?format=csv"
  ```
- **Resolution:**
  - `401`/`403`: Ensure you are logged in on the exact same origin (`127.0.0.1:5173`) so Vite proxies `/api/v1` with your session cookie.
  - `404`: That assessment ID either does not exist in the active database or belongs to a different student account. Open `/app/assessments` and export one of your own runs.
  - Browser blocks new tab on **Print / PDF Report**: Allow popups for `http://127.0.0.1:5173` or copy the `Print / PDF Report` link (`href="/api/v1/assessments/<id>/export/?format=html"`) into the address bar.
