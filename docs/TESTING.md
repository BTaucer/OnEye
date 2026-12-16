# Testing

Everything below runs against a real stack (Docker, Postgres 17) through the frontend origin, with real sessions and CSRF like a browser. The stack needs `DEV_LOGIN=true` and `core_seed`.

Do not point the scripts at a stack you care about without thinking: they create users (`e2e-*`, `load-*`, `smoke-*`, `swipe-*`), images and rounds dated after the newest existing round. Use a separate compose project for tests:

```sh
# Do all of this through one wrapper script that exports these variables, so no command can reach your own stack by mistake.
export BACKEND_PORT=8100 FRONTEND_PORT=3100 DEV_LOGIN=true CSRF_TRUSTED_ORIGINS=http://localhost:3100 SESSION_COOKIE_SECURE=false
docker compose -p oneyetest up -d --build
docker compose -p oneyetest exec backend uv run manage.py core_seed
export BASE_URL=http://localhost:3100 COMPOSE_PROJECT_NAME=oneyetest   # BASE_URL = target; the project is used for docker exec
docker compose -p oneyetest down -v --rmi local                         # when finished
```

## What runs

| What | Command | Covers |
|---|---|---|
| Unit and API tests (SQLite) | `cd backend && uv run pytest -q` | rules, scoping, no origin leaks, query counts, image cycles, scheduler |
| Layers, migrations | `check_layers.py backend`, `uv run manage.py makemigrations --check` | |
| Frontend | `cd frontend && pnpm lint && npx tsc --noEmit && pnpm build` | |
| `scripts/e2e.py` | `uv run --with requests --with pillow python scripts/e2e.py` | one full day with 6 players: judge 8, pick, own result, early requests refused, no origin before the end, close, reveal, points vs hand computation, leaderboard, history, analytics, CSV, ban, delete, and `game_advance` opening and closing by time |
| `scripts/load.py` | `... python scripts/load.py --users 30 --days 3` | 30 concurrent players, 3 days, parallel double vote and double pick (exactly one wins), no 5xx, points and tallies vs hand computation, cumulative scores |
| `scripts/browser_smoke.py` | `uv run --with playwright python scripts/browser_smoke.py` | headless Chrome 390x844: three players play the round, reloads, home in every step, `/porota` redirect, overflow, console errors, admin pages. Screenshots in `SHOT_DIR` |
| `scripts/swipe_smoke.py` | `uv run --with playwright --with requests --with pillow python scripts/swipe_smoke.py` | touch swipes: right, left, short drag, button |

`scripts/common.py` holds the shared session, upload and hand-computation helpers. The e2e and load scripts need `COMPOSE_PROJECT_NAME` for the parts that run commands in the backend container.

## By hand (not scripted)

- Upgrade from the previous version: `git archive HEAD | tar -x -C <dir>`, copy `compose.override.example.yml` to `compose.override.yml` there, start it in the same compose project (give the same `POSTGRES_*` values to both runs), then start the new version on the same volumes. Start the old version, create players and rounds in selection, voting and revealed, then start the new one on the same volumes. Migrations 0003 to 0005 (challenges), 0003/0004 (contents) and 0002 (juries) must run, nothing is lost, and the revealed results stay identical.
- Image cycles: in a Django shell, call `round_prepare_day(user=None, day=...)` for 60 consecutive days with 100 + 100 images. Every image appears once in each 25 days, never twice in a day.
- Parallel `game_advance`: start several processes that wait for the same instant, then call the command. One prepares the days; the others do nothing and exit 0.
- Admin bulk upload of 200 images through `/admin/sadrzaj` in a headless browser takes about 5 s; today opens and tomorrow is prepared within one scheduler cycle (about 60 s).

- Leaderboards (iteration 5): on a fresh stack, let 4 players finish a round (judge 8, pick). `/poredak` shows "4/5" and no rows. A fifth finishes: the board appears on the open page within about 35 s without reloading. Compare every row with a hand computation (majority over all votes so far; unfinished players, admins and banned users are not listed). Close the round and check that the live points equal the final monthly points. Move a round's date in a Django shell to 30 Nov / 1 Dec / 31 Dec to check the month boundaries and that all-time points stay separate. Hide the page (override `document.visibilityState`): no requests to `leaderboard/today/` until it is visible again.
- Going live: with old images, an open round with one player halfway and a prepared draft, click "Ukloni sve slike". The halfway player must still be able to judge, pick and see the result; the draft is gone; then upload 100 + 100 images through the page and check that tomorrow's draft uses only the new ones. Shift `closes_at` of the round and `opens_at` of tomorrow into the past in a shell and run `game_advance` to check that the round closes and the next day opens.
- Remove all against `game_advance` on Postgres: in a Django shell start threads that wait on a barrier, then run `round_advance_due` and `content_pool_clear` at once, 60 times. There must be no `OperationalError` (deadlock) and no draft with removed images. SQLite cannot show this: it needs the Postgres row locks (lock order: the image pool first, then challenge rows).

## Not covered

Google sign-in (needs real credentials), real wall-clock midnight (rounds are closed through the admin button or by short times), load beyond about 30 users.
