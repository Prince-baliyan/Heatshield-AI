# HeatShield AI — Deployment Guide & Checklist

**Status:** Pre-production specification. A passing local `vite build` or local `runserver` check does **not** establish production deployment readiness.

## 1. Deployment Architecture

In production, deploy the built frontend static bundle (`frontend/dist/`) behind a TLS-terminating reverse proxy (e.g., Nginx or Caddy) and serve the Django backend via a production WSGI/ASGI server (`gunicorn` or `uvicorn`) connected to MySQL 8.0.

## 2. Backend Production Requirements

1. **Environment & Secrets (`backend/.env`):**
   - Set `DJANGO_DEBUG=False`.
   - Generate and set a strong random `DJANGO_SECRET_KEY` (startup raises `ImproperlyConfigured` if empty or placeholder when `DEBUG=False`).
   - Restrict `DJANGO_ALLOWED_HOSTS` to exact deployment hostnames.
   - Set exact origins in `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` (never use wildcards with credentialed cookies).
2. **HTTPS, Cookies & HSTS:**
   - `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` default to `True` when `DJANGO_DEBUG=False`.
   - Set `DJANGO_SECURE_SSL_REDIRECT=True` (or handle TLS redirect at the reverse proxy) and configure `DJANGO_SECURE_HSTS_SECONDS` (e.g., `31536000`) once HTTPS is verified.
   - For cross-site frontends over HTTPS, configure `DJANGO_SESSION_COOKIE_SAMESITE=None` and `DJANGO_CSRF_COOKIE_SAMESITE=None`.
3. **Static Files & Shared Cache (Required Before Production):**
   - `STATIC_ROOT` is configured at `BASE_DIR / "staticfiles"`. Configure a production static file strategy (e.g., Nginx `alias` to `backend/staticfiles/` or installing `whitenoise`) and run `python manage.py collectstatic --noinput` for Django Admin assets.
   - `LocMemCache` is currently used by default (no Redis client library is installed in `backend/requirements.txt`). Before running multiple backend workers, install the `redis` Python client (`redis>=5`) alongside a running Redis server and configure Django's `CACHES` (`django.core.cache.backends.redis.RedisCache`) so DRF `auth_login` (`5/minute`) and `auth_register` (`10/hour`) throttles apply across all workers.
4. **Database & Migrations:**
   - Use MySQL 8.0 (`utf8mb4`) with a least-privilege database user (`heatshield_app`) and strong password.
   - Run `python manage.py migrate` and `python manage.py check --deploy` before serving traffic.
   - Never store `.sql` database dumps or `.env.save*` files inside the repository or web-accessible directories.

## 3. Frontend Production Build

Configure `frontend/.env.production` (public variables only; never store secrets):
```env
VITE_API_BASE_URL=https://api.example.com/api/v1
```
Then build:
```bash
cd frontend
npm ci
npm run typecheck
npm run build
```
Serve `frontend/dist/` over HTTPS and route SPA paths (`/`, `/login`, `/register`, `/app/*`) to `index.html`.

## 4. Pre-Release Verification Gate

- [ ] `python manage.py check --deploy` passes with zero unresolved warnings on the target host.
- [ ] `python manage.py migrate --check` confirms all migrations are applied.
- [ ] `python manage.py test` passes cleanly.
- [ ] `npm run typecheck && npm run build` passes cleanly.
- [ ] No `.env` backups or `.sql` dumps remain in the deployment directory.
- [ ] HTTPS certificate, CSRF cookies, and cross-origin credentials verified in browser.
