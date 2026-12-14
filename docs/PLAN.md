# OnEye — implementation plan

Source spec: `DM2026_implementacija.docx` (Croatian). This file is the contract every agent builds against.
If the docx and this file disagree, **this file wins**. If you must deviate from the contract, write the
deviation under "Contract changes" at the bottom with your agent name.

## 0. What the game is (short)

Daily round ("dnevni krug"), mobile-first PWA, UI text in **Croatian**.

1. **Selection** — every signed-in player sees a few AI-generated images (labelled as AI) and picks the one most
   likely to fool others. One pick per round, final.
2. **Voting** — the server builds the jury set = distinct picked AI images + admin-prepared real images, shuffled.
   A random subset of active users becomes the jury. Each juror votes "Propusti u feed" (accept) or
   "Zaustavi objavu" (reject) on every item, **except items they picked themselves**. Origin is never sent to
   the client before reveal. Votes are invisible to others.
3. **Reveal** — per item: majority → accepted/rejected; tie or no votes → no_majority (no points for anyone on that
   item). Points: player +1 per item they picked that was accepted. Juror +1 per vote that matches truth
   (accept real / reject AI) on items with a majority. Then origin, decisions, counts and points are shown.
   Accepted items form the shared feed ("zajednički feed").

Roles: guest, user (player), juror (per-round flag on a user), admin (`is_staff`).

## 1. Stack decisions (deviations from the docx)

| docx says | we do | why |
|---|---|---|
| Supabase Postgres | Postgres 17 in Docker | user decision |
| Supabase Auth + Google | Google Identity Services button in Next → ID token → Django verifies with `google-auth` → Django session cookie. **Dev login** (email only) when `DEV_LOGIN=true`, so the app runs before Google credentials exist | no Supabase |
| Supabase Storage | Django `MEDIA_ROOT` on a Docker volume, served by Django at `/media/`, proxied by Next | simplest |
| Edge Functions + RLS | Django services (rules, transactions) + selectors with `visible_to(user)` + DB unique constraints | toolbox:django rules |
| React + Vite PWA, Vercel | Next.js 16 (app router) + `app/manifest.ts` + `public/sw.js`, in Docker | user decision |
| Admin pages | Next.js admin pages over a staff-only `backoffice` API. Django admin stays as a fallback | docx lists the admin components |

Same-origin: the browser only talks to Next (port 3000). Next rewrites `/api/:path*/` and `/media/:path*` to
`http://backend:8000`. Auth = Django session cookie + CSRF (`csrftoken` cookie → `X-CSRFToken` header).
Time zone: `Europe/Zagreb`. Google client id is served at runtime by `/api/auth/config/` (no build args).

## 2. Rules every agent follows

**Backend** — read and obey these before writing code:
- `/home/will/.claude/plugins/cache/toolbox/toolbox/0.20.0/skills/django/SKILL.md` and its `references/*.md`
- `/home/will/.claude/plugins/cache/toolbox/toolbox/0.20.0/skills/python/SKILL.md`
- Layering: models (QuerySet with `visible_to(user)`) → `selectors.py` → `services.py` → `views.py` (one API class per
  operation, nested Input/Output serializers). Admin/commands go through services. `apps/core` has BaseModel,
  ApplicationError, exception handler — reuse them. Follow `apps/items` style (it gets deleted by agent A).
- Business-rule failures raise `ApplicationError` (400), policy failures `PermissionDenied` (403).
- Every rule in §0 is enforced server-side **and** by a DB constraint where possible.
- Done = `uv run pytest` passes, `python3 .../django/scripts/check_layers.py backend` exits 0, `uv run manage.py
  makemigrations --check` clean.
- Backend agents test with pytest (SQLite). **Do not run `docker compose`** — only the QA agent does.

**Frontend**:
- Next.js 16.5 — APIs differ from older versions. Read `frontend/node_modules/next/dist/docs/` for anything you
  are unsure about. Tailwind v4. pnpm.
- All HTTP goes through `frontend/lib/api.ts` (written by agent D). Do not call `fetch` elsewhere.
- Croatian UI text. Mobile-first (design at 390px wide), touch targets ≥ 48px, WCAG 2.1 AA contrast,
  every icon button has an accessible name, never use colour alone (text + icon too), keyboard navigable.
- **Mobile-only, 430px max column** (admin included): the root layout renders everything in one centred phone-width column (`max-w-[430px]`); no `sm:/md:/lg:` breakpoints, no wide tables (tables render as stacked cards), fixed elements (bottom nav, modals) are constrained to the column. Check every route at 390px for horizontal overflow (`scripts/browser_smoke.py`).
- Colours: navy `#0B1F3A` (background/base), teal `#14B8A6` (interactive: buttons, selection), yellow `#FACC15`
  (points, results, daily challenge highlights). **Never** use colour or any badge to hint at AI vs real before
  reveal. Images before reveal get `alt="Slika za procjenu"` — no hints.
- Done = `pnpm lint` and `pnpm build` pass. Frontend agents **do not run docker compose**.

**Everyone**: stay inside the files you own (§5). Don't reformat other agents' files.

## 3. Data model (Django apps under `backend/apps/`)

Dependency DAG: `users ← contents ← challenges ← juries ← scores ← game`; `analytics` and `backoffice` sit on top.

- **users** — `User(AbstractUser)` set as `AUTH_USER_MODEL = "users.User"`: `email` (unique), `google_sub`
  (unique, nullable), `nickname` (auto-generated Croatian adjective+noun+number, unique, editable),
  `pseudonym` (UUID, unique — used in analytics/exports instead of identity), `consented_at` (nullable),
  `last_seen_at` (nullable). `is_active=False` = banned. `is_staff` = admin.
- **contents** — `Content`: `image` (stored as `<uuid4>.webp`, re-encoded with Pillow → EXIF/metadata stripped;
  accept JPEG/PNG/WebP only, ≤ 10 MB, verified by Pillow), `origin` (`ai` | `real`), `title` (internal),
  `category`, `is_removed`. `Report`: `user`, `content`, `challenge` (nullable), `reason`, `status`
  (`open` | `resolved`), `resolved_by`.
- **challenges** — `Challenge`: `date` (unique), `title`, `status` (`draft` | `selection` | `voting` | `revealed`),
  `ai_options` (M2M Content, origin must be ai), `real_contents` (M2M Content, origin must be real),
  `selection_ends_at`, `voting_ends_at`, `jury_size` (default 5). `Submission`: `user`, `challenge`,
  `content` — unique(user, challenge); content ∈ challenge.ai_options.
- **juries** — `JuryItem`: `challenge`, `content`, `position` (random), `accept_count`, `reject_count`,
  `decision` (`pending` | `accepted` | `rejected` | `no_majority`) — unique(challenge, content).
  `JuryMember`: `challenge`, `user` — unique. `Vote`: `user`, `item`, `decision` (`accept` | `reject`),
  `confidence` (nullable 1–3), `created_at` — unique(user, item).
- **scores** — `ScoreEntry` ledger: `user`, `challenge`, `role` (`player` | `juror` | `adjustment`), `points`,
  `item` (nullable), `reason`, `created_by` (nullable, for admin adjustments). Totals are always `Sum` over this.
  Admins never edit entries; they add an `adjustment` with a required reason.
- **game** — no models. Owns round lifecycle services and the "today" view:
  - `round_open(challenge)`: draft → selection (validates ≥2 AI options, ≥1 real).
  - `round_start_voting(challenge)`: selection → voting. Creates JuryItems (distinct submitted AI contents + all
    real contents, shuffled positions). Jury = random sample of `min(jury_size, n)` from candidates: active,
    consented users who submitted this round or were seen in the last 3 days.
  - `round_close(challenge)`: voting → revealed. Tallies votes, sets decisions, writes ScoreEntries. Idempotent.
  - Management command `game_advance`: moves selection→voting after `selection_ends_at` and voting→revealed after
    `voting_ends_at`. Runs every 60 s in the `scheduler` compose service.
  - "Current challenge" = the newest challenge in `selection` or `voting`; else the newest `revealed`; else none.
- **analytics** — `ActivityEvent`: `user`, `event` (`login`, `app_open`, `challenge_view`, `submission`, `vote`,
  `reveal_view`, `rules_view`), `challenge` (nullable), `created_at`. Services record server-side events;
  clients may POST only `app_open`, `challenge_view`, `reveal_view`, `rules_view`.
- **backoffice** — no models, staff-only APIs (permission: `is_staff`), calling other apps' services/selectors.

## 4. API contract

All paths end in `/`. JSON unless noted. Errors: `{"message": str, "extra": {...}}` (validation errors put field
errors in `extra.fields`). `401` = not signed in, `403` = no permission / not consented, `404` = not visible.
Image URLs are relative (`/media/…`). **No player-facing response contains `origin` before the round is revealed.**

### Auth & users (agent A)
| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/api/auth/config/` | – | `{google_client_id: str\|null, dev_login_enabled: bool, invite_required: bool}` — also sets `csrftoken` cookie |
| POST | `/api/auth/google/` | `{credential, invite_code?}` | `Me` |
| POST | `/api/auth/dev-login/` | `{email, invite_code?}` | `Me` (404 unless `DEV_LOGIN=true`) |
| POST | `/api/auth/logout/` | – | 204 |
| GET | `/api/auth/me/` | – | `Me` or 401 |
| POST | `/api/users/me/consent/` | – | `Me` |
| POST | `/api/users/me/update/` | `{nickname}` | `Me` |
| POST | `/api/users/me/delete/` | – | 204 (deletes account + personal rows; score/vote tallies already stored on items stay correct) |
| POST | `/api/analytics/events/` | `{event, challenge_id?}` | 204 |
| POST | `/api/contents/<id>/report/` | `{reason, challenge_id?}` | 201 |

`Me = {id, email, nickname, is_staff, has_consented}`. Invite: if env `INVITE_CODE` is set, a **new** account
needs the code. Game endpoints require a consented, active user (403 `"Potrebna je privola"` otherwise).

### Player (agent B)
| Method | Path | Response |
|---|---|---|
| GET | `/api/game/today/` | `Today` (below) |
| GET | `/api/challenges/<id>/options/` | `[{id, image_url}]` — only while `selection` |
| POST | `/api/challenges/<id>/submit/` `{content_id}` | 201 `{content_id, image_url, submitted_at}` |
| GET | `/api/challenges/<id>/jury/` | `{items: [{item_id, image_url, my_vote: "accept"\|"reject"\|null}], voted, total}` — jurors only, while `voting`, own picks excluded, ordered by position |
| POST | `/api/challenges/<id>/jury/vote/` `{item_id, decision, confidence?}` | 201 `{item_id, decision}` — one per item, final |
| GET | `/api/challenges/<id>/reveal/` | `Reveal` — only when `revealed` |
| GET | `/api/challenges/history/` | `[{id, date, title, my_points}]` revealed rounds, newest first |
| GET | `/api/scores/leaderboard/` | `[{rank, nickname, points, challenges_played, jury_accuracy: float\|null, fooled_count, is_me}]` |
| GET | `/api/scores/me/` | `{total_points, rank, challenges_played, jury_accuracy, fooled_count}` |

```
Today = {
  challenge: null | {id, date, title, status, selection_ends_at, voting_ends_at},
  my_submission: null | {content_id, image_url, submitted_at},
  is_juror: bool,
  jury_progress: null | {voted, total},
  tasks: [{key: "select"|"jury", label, done: bool}],
  total_points, rank,
  leaderboard_top: [{rank, nickname, points, is_me}],   // top 5
  last_revealed_challenge_id: int | null
}
Reveal = {
  challenge: {id, date, title},
  items: [{item_id, image_url, origin: "ai"|"real", decision, accept_count, reject_count,
           my_vote, my_vote_correct: bool|null, i_submitted: bool, submitted_by_count}],
  my_points: {player, juror, total}
}
```

### Backoffice (`/api/backoffice/…`, staff only)
| Owner | Method | Path | Notes |
|---|---|---|---|
| A | GET | `contents/?origin=&include_removed=` | `[{id, image_url, origin, title, category, is_removed, created_at, used_in_count}]` |
| A | POST | `contents/create/` | **multipart** `image, origin, title, category` |
| A | POST | `contents/<id>/update/` | `{title, category, origin}` — origin change refused once used in a non-draft challenge |
| A | POST | `contents/<id>/remove/` | soft remove |
| A | GET | `users/` | `[{id, nickname, email, is_staff, is_active, date_joined, last_seen_at}]` |
| A | POST | `users/<id>/ban/`, `users/<id>/unban/` | |
| A | GET | `reports/` / POST `reports/<id>/resolve/` `{remove_content: bool}` | |
| B | GET | `dashboard/` | `{users_total, users_active_7d, challenge: null\|{id, title, status, submissions, votes, jurors_done, jurors_total}}` |
| B | GET | `challenges/` | `[{id, date, title, status, submissions, jurors, votes}]` |
| B | GET | `challenges/<id>/` | full: fields + `ai_option_ids`, `real_content_ids`, `submissions`, `jurors: [{nickname, voted, total}]`, `items` |
| B | POST | `challenges/create/`, `challenges/<id>/update/` (draft only) | `{date, title, ai_option_ids, real_content_ids, selection_ends_at, voting_ends_at, jury_size}` |
| B | POST | `challenges/<id>/open/`, `/start-voting/`, `/close/` | lifecycle |
| B | POST | `users/<id>/adjust-points/` | `{challenge_id, points, reason}` |
| B | GET | `users/<id>/stats/` | `{points, challenges_played}` (frontend merges with users list) |
| C | GET | `analytics/` | `{participation_by_day: [{date, active_users, submissions, votes}], detection_accuracy: {overall, ai, real}, juror_agreement, items: {correct, incorrect, no_majority}, user_accuracy: [{pseudonym, votes, accuracy}], most_fooling: [{content_id, image_url, origin, fooled_share, votes}]}` |
| C | GET | `analytics/export/?table=votes\|submissions\|events\|scores` | CSV, users as `pseudonym` only |

## 5. Agents, waves, file ownership

| Wave | Agent | Owns |
|---|---|---|
| 1 | **A backend-foundation** | `backend/config/**`, `backend/apps/{core,users,contents,analytics(model+event API+record service)}`, `backend/apps/backoffice` (skeleton, `IsStaff` permission, A's endpoints), `backend/pyproject.toml`, `backend/Dockerfile`, `compose.yml`, `.env.example`. Deletes `apps/items`. Deletes old migrations dir state if needed (fresh DB is fine). |
| 1 | **D frontend-shell** | `frontend/app/{layout.tsx,globals.css,manifest.ts,page.tsx(landing),login,pravila,o-eksperimentu,privola,profil}`, `frontend/app/(app)/layout.tsx` (AuthGuard + Navbar), `frontend/components/shared/**`, `frontend/lib/**` (api client for the **whole** §4 contract + types), `frontend/public/**` (logo SVG, icons, `sw.js`), `frontend/next.config.ts` |
| 2 | **B backend-game** | `backend/apps/{challenges,juries,scores,game}`, B's backoffice endpoints in `apps/backoffice`, `scheduler` service in `compose.yml` |
| 2 | **E frontend-player** | `frontend/app/(app)/{pocetna,izazov,porota,otkrivanje,poredak}/**`, `frontend/components/player/**`, `frontend/components/jury/**`, `frontend/components/results/**` |
| 2 | **F frontend-admin** | `frontend/app/admin/**`, `frontend/components/admin/**` |
| 3 | **C backend-analytics** | analytics selectors + C's backoffice endpoints |
| 4 | **G qa-integration** | `backend/apps/core/management/commands/core_seed.py`, `scripts/**`, `docs/TESTING.md`; may fix bugs anywhere (smallest change) |

Wave 2 starts when A and D are done. Wave 3 starts when B is done. Wave 4 when everything is done.

### Frontend routes
| Route | Who | Component names (docx table 2) |
|---|---|---|
| `/` | guest landing: logo, short goal, "Prijavi se putem Googlea", links to rules + experiment/privacy. Signed-in → redirect `/pocetna` | LoginPage |
| `/login` | Google button (GIS) or dev-login form; optional invite code field | LoginPage |
| `/pravila`, `/o-eksperimentu` | public info pages (rules; experiment context, data collected, voluntariness, deletion) | – |
| `/privola` | must accept before playing (POST consent) | – |
| `/pocetna` | daily hub: date + status, points, top-5, tasks, "Započni izazov", "Sudjeluj u poroti" card | HomePage |
| `/izazov` | pick 1 AI image (cards, zoom modal, "Potvrdi odabir" → confirm modal) then confirmation | ChallengePage, ImageSelection, SubmissionConfirmation |
| `/porota` | one image at a time, "Propusti u feed" / "Zaustavi objavu", optional confidence, progress | JuryPage, ImageVotingCard, VotingProgress |
| `/otkrivanje/[id]` | reveal: all items with origin, decision, counts, my vote correct, points split; highlight AI that got through and real that got stopped | RevealPage |
| `/poredak` | leaderboard + my stats + history | ScoreboardPage |
| `/profil` | account info, logout, rules, experiment info, delete account (confirm) | ProfilePage |
| `/admin` | dashboard | AdminDashboard |
| `/admin/sadrzaj` | upload/list/edit/remove content, reports | ContentManager |
| `/admin/izazovi` | create/edit/open/start voting/close; status of answers | ChallengeManager |
| `/admin/korisnici` | list, ban/unban, adjust points | UserManager |
| `/admin/analitika` | tables + simple charts + CSV export links | AnalyticsPage |

Shared components (D): `Navbar`, `ImageCard`, `Modal`, `StatusBadge`, `LoadingScreen`, `Button`, `Logo`, `AuthGuard`
(redirects guests to `/`, unconsented to `/privola`, non-staff away from `/admin`).

## 6. Environment (`.env`)

`SECRET_KEY`, `POSTGRES_*`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` (must include the public frontend origin),
`GOOGLE_CLIENT_ID`, `DEV_LOGIN` (true locally, false in prod), `INVITE_CODE` (optional),
`SESSION_COOKIE_SECURE` (true behind HTTPS), `BACKEND_PORT`, `FRONTEND_PORT`.

## 7. Contract changes

(agents append here)

### Agent A (backend-foundation)
- `Report.challenge_id` and `ActivityEvent.challenge_id` are plain `PositiveBigIntegerField`s, not FKs (contents/analytics cannot depend on the later `challenges` app without a migration cycle). Not validated against Challenge; agent B may validate in services if wanted.
- Contract for agent B: `Challenge.ai_options` M2M must use `related_name="ai_challenges"` and `real_contents` `related_name="real_challenges"`. `ContentQuerySet.with_usage()` annotates `used_in_count`/`used_in_started_count` from them (0 until they exist), and origin changes are refused once used in a non-draft challenge.
- `/api/auth/google/` and `/api/auth/dev-login/` enforce CSRF (anonymous DRF views skip it otherwise): the frontend must call `/api/auth/config/` first and send `X-CSRFToken`.
- `POST /api/analytics/events/` and report endpoint require `IsConsented`. Unauthenticated requests get 401 (`apps.core.authentication.SessionAuthentication401`).
- Backoffice ban/unban/report-resolve/content endpoints return the updated object (not 204). Backoffice urls are split per area: `apps/backoffice/urls.py` includes `urls_contents`, `urls_users`, `urls_reports`; B adds `urls_game`, C `urls_analytics`.

### Agent B (backend-game)
- Added `POST /api/challenges/<id>/jury/report/` `{item_id, reason}` -> 201 (empty body). Jurors only, voting round only, item must belong to the challenge. Jury items expose **no `content_id`** (only `item_id`, `image_url`, `my_vote`); the content is resolved server-side and a `Report` is created with `challenge_id`.
- `jury_accuracy` is a float in 0..1 (not a percentage) or `null` when the user has no votes on majority items.
- `rank` (Today, `/scores/me/`) is `null` for a user with no played round and 0 points. Leaderboard ranks use standard competition ranking (1, 2, 2, 4). The leaderboard lists active users with at least one played (revealed) round or non-zero points; `challenges_played` = revealed rounds where the user submitted or was a juror.
- Error statuses: not a juror -> 403 `"Niste u poroti ovog izazova."`; wrong phase (options/submit/jury/vote/reveal) -> 400 with a Croatian message; draft challenges are 404 for players. Submit and vote also refuse after `selection_ends_at` / `voting_ends_at` even if `game_advance` has not run yet.
- `Today.tasks` is `[]` when no round is running (revealed or none); `select` is present in selection and voting, `jury` only for jurors in voting. `jury_progress` is non-null only for a juror while voting.
- Backoffice: lifecycle, create and update endpoints return the same full challenge detail as `GET challenges/<id>/` (create = 201). Detail `items` = `[{item_id, content_id, image_url, origin, position, decision, accept_count, reject_count, submitted_by_count}]`; `jurors` = `[{nickname, voted, total}]`. `POST users/<id>/adjust-points/` returns 201 `{id, points, challenges_played}` (the user's new totals, `id` = ledger entry). Update accepts partial bodies. Create/update validate: AI options are origin `ai` and not removed, real contents origin `real`, date unique, `selection_ends_at < voting_ends_at`; open needs >= 2 AI options and >= 1 real content.
- `scheduler` compose service runs `game_advance` every 60 s; it only `depends_on` backend (started), so its first run may fail before migrations finish and simply retries.
- Public selectors for analytics (agent C): `apps.juries.selectors.vote_list(user=None, filters={"challenge_id"})`, `jury_item_list`, `jury_majority_vote_list`, `jury_correct_vote_list`; `apps.scores.selectors.score_entry_list`, `score_stats_list`; `apps.challenges.selectors.challenge_list`, `submission_list`. Pass `user=None` (system scope) or the staff user.

### Agent C (backend-analytics)
- `GET /api/backoffice/analytics/` follows §4 exactly; optional `?challenge_id=`. Shares are 0..1 floats or `null`. `detection_accuracy` and `juror_agreement` count votes on **revealed** rounds only (a vote is correct = accept real / reject AI, no_majority items included); `juror_agreement` excludes no_majority items. `items` counts revealed jury items (`correct` = accepted real or rejected AI). `participation_by_day` covers all rounds (no origin involved), days in Europe/Zagreb, `date` is `YYYY-MM-DD`. `user_accuracy[].pseudonym` is the UUID string. `most_fooling` groups by content, top 10 by `fooled_share`.
- `GET /api/backoffice/analytics/export/?table=votes|submissions|events|scores[&challenge_id=]` streams CSV (`text/csv`, attachment `oneye-<table>.csv`); unknown/missing table -> 400. Votes export: `origin` and `correct` are blank for unrevealed rounds. Datetimes are ISO 8601 UTC.

### Agent G (qa-integration)
- Added `core_seed` management command (`apps/core`) and `challenge_delete` service (used by `--reset-round`).
- Fixed staff-as-player bug: `Vote.visible_to(staff)` returns all rows, so `vote_find` (double-vote check) and the `my_vote` subqueries in `apps/juries/selectors.py` now also filter `user_id`.
- Frontend: backoffice report objects use `content_image_url`, `user_nickname`, `challenge_id`, `created_at`.
- compose: backend healthcheck on `/api/auth/config/`; scheduler/frontend wait for `service_healthy`.
