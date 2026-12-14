# OnEye

Daily AI-or-real image game (Croatian UI, mobile-only PWA). Django 6 + DRF (uv) backend, Next.js 16 frontend, Postgres 17, all in one `compose.yml` (services: postgres, backend, scheduler, frontend). Spec and contract: `docs/PLAN.md`. Tests: `docs/TESTING.md`.

## Run

```sh
cp .env.example .env                                   # local values; DEV_LOGIN=true here
cp compose.override.example.yml compose.override.yml   # publishes :3000 and :8000 locally only
docker compose up -d --build
docker compose exec backend uv run manage.py core_seed                 # demo data + today's round in "selection"
docker compose exec backend uv run manage.py users_make_staff --email you@example.com   # make a real admin
```

- App: http://localhost:3000 (open it in a phone-sized window; the browser only talks to Next, which proxies `/api` and `/media` to Django, so no CORS)
- Django admin (fallback): http://localhost:8000/admin/ (needs `createsuperuser`)
- Demo logins (dev login, e-mail only, needs `DEV_LOGIN=true`): admin `admin@oneye.local` (staff, opens `/admin`), players `igrac1@oneye.local` ... `igrac8@oneye.local` (already consented).

### `core_seed`

Idempotent. Creates the staff user, 8 consented players, 8 AI + 6 "real" generated placeholder images (uploaded through the content service) and today's challenge in `selection` (selection ends at least 2 h from now). `--reset-round` deletes today's round (with its submissions, votes, scores) and creates a fresh one; users and images are reused.

The `scheduler` service runs `game_advance` every 60 s (selection -> voting -> revealed by `*_ends_at`). Run it by hand: `docker compose exec backend uv run manage.py game_advance`.

## Google login

Set `GOOGLE_CLIENT_ID` in `.env` (OAuth client of type "Web application" in Google Cloud Console). Add your app origin (`http://localhost:3000`, and `https://your-domain` in prod) under "Authorised JavaScript origins". The id is served at runtime by `/api/auth/config/`, no rebuild needed. Leave it empty to hide the Google button.

## Deploy (Dokploy)

`compose.yml` publishes no host ports; Traefik reaches `frontend:3000` and `backend:8000` over the Docker network.
`compose.override.yml` (local ports) is gitignored, so it never reaches the server.

1. Dokploy → Project → Create Service → **Compose**, source = this Git repo, branch, Compose Path `./compose.yml`.
2. **Environment** tab: paste `.env.prod` (kept locally, gitignored). `DEV_LOGIN` defaults to `false`.
3. **Domains** tab: `oneye.stribor.xyz` → service `frontend`, port 3000, HTTPS, Let's Encrypt.
   `oneye-api.stribor.xyz` → service `backend`, port 8000 (Django admin only). DNS A records must point at the server first.
4. **Advanced**: enable **Isolated Deployments** (service names like `postgres` are generic).
5. Deploy. Then in the backend container terminal: `uv run manage.py users_make_staff --email you@gmail.com` (after your first Google login).
6. Redeploy from here: `just deploy` (needs `DOKPLOY_URL`, `DOKPLOY_API_KEY`, `DOKPLOY_COMPOSE_ID` in your shell env or `.env`).

Volumes `postgres_data` and `media_data` are named, so they survive redeploys and work with Dokploy volume backups.

## Production checklist

- `DEV_LOGIN=false` (otherwise anyone can sign in with any e-mail)
- Strong `SECRET_KEY` and `POSTGRES_PASSWORD`
- `ALLOWED_HOSTS=oneye.stribor.xyz,oneye-api.stribor.xyz,backend,localhost` (`backend`/`localhost` for the Next proxy and the healthcheck)
- `CSRF_TRUSTED_ORIGINS=https://oneye.stribor.xyz,https://oneye-api.stribor.xyz`
- `SESSION_COOKIE_SECURE=true`
- `GOOGLE_CLIENT_ID` set; Google Console "Authorized JavaScript origins": `https://oneye.stribor.xyz` (no redirect URI needed)
- Optional `INVITE_CODE` to restrict sign-ups

## Develop without Docker

```sh
cd backend && uv run manage.py migrate && uv run manage.py runserver   # SQLite, local settings
cd frontend && BACKEND_URL=http://localhost:8000 pnpm dev
```

## Checks

```sh
cd backend && uv run pytest && uv run manage.py makemigrations --check
python3 <toolbox>/skills/django/scripts/check_layers.py backend
cd frontend && pnpm lint && pnpm build
uv run --with requests --with pillow python scripts/e2e.py     # against the running stack
uv run --with requests --with pillow python scripts/load.py
```

Backend layout follows the toolbox Django rules: `apps/<app>/` with `models/` -> `selectors.py` -> `services.py` -> `views.py`.
