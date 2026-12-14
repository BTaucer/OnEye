# Testing (English)

All runs are against the real stack (Docker, Postgres 17) through the frontend origin http://localhost:3000, using real sessions and CSRF like a browser. Stack must be up and seeded (`core_seed`, `DEV_LOGIN=true`). The scripts create their own users (`e2e-*`, `load-*`) and rounds dated after the newest existing round, so they are re-runnable; afterwards run `core_seed --reset-round` (or `docker compose down -v` and start again) for a clean demo.

## What is covered

| Area | Where | Rerun |
|---|---|---|
| Unit/API tests (SQLite): rules, scoping, no origin leaks, query counts | `backend/apps/*/tests` (107 tests) | `cd backend && uv run pytest` |
| Layering, migrations, lint, build | check_layers, `makemigrations --check`, `pnpm lint && pnpm build` | see README |
| Single user + small group, full day | `scripts/e2e.py` (~570 checks): config/CSRF, dev login, consent, content upload via proxy (multipart), `/media` through :3000, select, jury (own pick excluded, double vote refused, non-juror 403, no `origin`/content ids before reveal), jury report -> admin reports, start-voting/close, reveal origin + points vs hand computation, scores/me, leaderboard (tie ranks), history, adjust-points, dashboard, analytics, CSV exports (pseudonyms only), ban/unban, logout, delete account, `game_advance` moves a round by time | `uv run --with requests --with pillow python scripts/e2e.py` |
| Multi-user stability, one day | `scripts/load.py`: 30 concurrent users (threads) login/consent/submit/vote/reveal; parallel duplicate submit/vote races (exactly one wins); no 5xx; counts and points equal a hand computation | `uv run --with requests --with pillow python scripts/load.py --users 30 --days 1` |
| Multi-day | `scripts/load.py --days 3`: 3 consecutive rounds (70 % participation after day 1); cumulative leaderboard/scores == sum of rounds, history, analytics per round and `participation_by_day` per day (activity is back-dated per round via a Django shell call) | `... load.py` (default 3 days) |
| Metrics collection | Activity events (login, app_open, challenge_view, submission, vote, reveal_view), analytics endpoint and CSV exports (votes, submissions, events, scores; users as pseudonym); `load.py` prints request latency percentiles | in e2e/load |
| Frontend smoke | every route returns 200 through :3000 with no error markup; `scripts/browser_smoke.py` (headless Chrome, 390 px): login, pick image + confirm modal, horizontal-overflow check on guest, player and admin routes | `uv run --with playwright python scripts/browser_smoke.py` |

## Results (last run)

- pytest 107 passed; check_layers 0 violations; makemigrations clean; `pnpm lint` and `pnpm build` pass.
- e2e: 571 checks, 0 failed.
- load (30 users, 3 days, 9 jury items per round): 1559 checks, 0 failed; 1359 requests in 36 s (about 38 req/s through Next -> gunicorn with 3 workers), latency p50 386 ms, p95 604 ms, p99 666 ms, max 2.5 s; 0 responses with status 5xx (the ~51 4xx are the deliberate race/refusal checks).
- Postgres-specific code (`SubqueryCount` in round close, leaderboard, scores/me) is exercised by all of the above and matches hand-computed points.
- Smoke: 19 frontend routes 200 (`/nope` 404); no horizontal overflow at 390 px on 14 checked pages.

## Bugs found by this QA pass

- Staff users playing the game: `visible_to(staff)` returned every vote, so the double-vote check and "my vote" in jury/reveal were wrong for admins. Fixed in `apps/juries/selectors.py`, regression test added.
- Admin reports page read the wrong image field (`content_image_url`).
- Scheduler could start before migrations: backend now has a healthcheck, scheduler waits for it.

## Not covered

Google sign-in (needs real credentials), the jury/reveal pages in the headless browser (covered via API in e2e), real multi-day wall-clock behaviour (back-dated instead), load beyond ~30 users.

## Iteration 2 results

- pytest 134 passed; check_layers 0 violations; makemigrations clean; `pnpm lint` and `pnpm build` pass. Fresh `compose down -v && up --build` + `core_seed`: logs clean, scheduler prints `Advanced N step(s), skipped M.`
- e2e: 542 checks, 0 failed (now also checks admins don't play, `step`, upcoming, `unused` filter; admin excluded from leaderboard/rank). load (30 users, 3 days): 1542 checks (1442 on re-run), 0 failed, 0 5xx, p95 about 420 ms.
- By hand: a draft with `selection_starts_at` in the past was opened by the scheduler within 60 s; a naive "08:00" is stored and returned as `08:00+01:00`; staff get 403 on submit/jury and are not on the leaderboard; analytics `accuracy_by_day`, `learning`, `content_accuracy` present and plausible after load. Jury rotation is covered by unit tests (`apps/game/tests/test_iteration2.py`), not by the load run (it uses jury size 100).
- Browser (`scripts/iter2_smoke.py player|analytics`, 390x844): home step card through select, wait_voting, jury, wait_results, results (button/link, nav dot only for select and jury); staff redirect and staff nav; admin form 08/16/21 prefill, follows date, "(HR vrijeme)", "Kopiraj za sljedeći dan", "Sljedećih 7 dana", "Neiskorištene"; analytics sections; no horizontal overflow. 0 problems.
- Fixes: `scripts/e2e.py` treated the staff admin as a player (leaderboard/challenges_played) and expected step `results` even while the seeded demo round was still running.
