# Frontend

React + Vite + TypeScript + Tailwind CSS.

## Setup
```bash
npm install
cp .env.example .env.local
npm run dev
```

`VITE_API_BASE_URL` configures the centralized API client and defaults to
`/api/v1`. In local development Vite proxies that path to
`VITE_API_PROXY_TARGET` (default `http://127.0.0.1:8000`), avoiding browser CORS
requirements. For a separately hosted backend, set `VITE_API_BASE_URL` to its
full `/api/v1` URL and allow the frontend origin in Django CORS. Vite reads
`.env.local` when it starts.

Run the backend in a separate terminal from `backend/`:
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

The React application includes:
- Public landing page (`/`) explaining the prototype scope and data transparency rules.
- Authentication pages (`/login`, `/register`) backed by Django session cookies and CSRF protection.
- Protected application workspace (`/app/*`) with overview analytics, assessment creation (`demo` illustrative scenarios and `observations` in `current` or `historical` mode), persisted assessment detail and CSV/HTML export, locations & OpenStreetMap representative point view, area comparison, role-aware data catalog/admin CRUD (`data-sources`, `datasets`, `observations`), and profile activity.

Backend weather responses and assessments marked `illustrative` are synthetic demos, not observed or verified real-world conditions. Assessment methods and categories are provisional; consult the backend warnings and data class alongside any result.

Type check, production build, and tests:
```bash
npm run typecheck
npm run build
npm test
```
