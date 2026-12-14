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

### Agent F2 (frontend, iteration 2)
- Times: `frontend/lib/time.ts` is the only formatter (hr-HR, Europe/Zagreb). The admin form sends naive `YYYY-MM-DDTHH:MM` strings for `selection_starts_at`, `selection_ends_at`, `voting_ends_at`; `jury_size: null` when the field is empty. The three times are required in the form.
- Today state is shared through `TodayProvider` (`lib/today.tsx`, refetched on each route change); the nav dot shows for `step.key` `select` or `jury`.
- The old `AdminNav` strip was removed; staff use the bottom nav (Pregled, Sadržaj, Izazovi, Korisnici, Analitika, Profil). Staff on player routes are redirected to `/admin`; login/consent send staff to `/admin`.
- Analytics: new fields `accuracy_by_day`, `learning`, `content_accuracy` are treated as optional (missing = empty).

### Agent H (backend, iteration 2)
- `today.step`: when the current challenge is `revealed` but dated **before today** (Zagreb) and a draft is scheduled, `step` is `upcoming` (not `results`), so yesterday's results do not hide today's schedule. A revealed round dated today or later still gives `results`. `next_challenge` is always the next scheduled draft (`selection_starts_at` in the future), read with system scope (drafts stay invisible to players, no ids or images exposed). `tasks` is `[]` for staff.
- `game_advance`: opens drafts whose `selection_starts_at` has passed; invalid drafts are reported once as `... preskočeno, nije moguće otvoriti (<reason>)` and skipped. Output ends with `Advanced N step(s), skipped M.`
- `jury_size` null = automatic; backoffice create/update accept `jury_size: null`, responses return `null`. Challenge list rows also include `selection_starts_at`, `selection_ends_at`, `voting_ends_at`.
- Django `PermissionDenied` messages now reach the JSON `message` (previously replaced by the DRF default), which is how `"Administratori ne sudjeluju u igri."` and `"Niste u poroti ovog izazova."` are returned. Staff also get 403 on `jury/`, `jury/vote/`, `jury/report/`.
- Analytics: all votes-based blocks (including existing `user_accuracy`, `detection_accuracy`, `most_fooling`) now exclude staff. New `accuracy_by_day`, `learning`, `content_accuracy` as in the "analytics for the professor's questions" subsection; `learning` values are `null` / 0 when no user has votes on 2 different days. `content_accuracy.decision_correct_count` = distinct jury items of that content whose majority decision was right (accepted real / rejected AI); `rounds` = distinct challenges.
- `GET /api/backoffice/dashboard/` `upcoming[].date` is `YYYY-MM-DD`. Seed: demo round `selection_starts_at = now - 1 min`, jury size automatic, drafts for the next 2 days at 08/16/21 with 4 AI + 4 real images each.
- `scripts/common.challenge_create` sets `selection_starts_at` to half of `sel_in` in the future so the scheduler cannot open the draft before the script does.

## 8. Iteration 2 — scheduled days, clear next step, admins don't play

Decided by the user and planner. Where this section conflicts with earlier sections, **it wins**.

### Product rules
- **Admins prepare everything:** admins upload both AI and real images (`/admin/sadrzaj`, already exists) and
  prepare a challenge per day, possibly days or weeks ahead. Players never upload.
- **Croatian time everywhere:** all times are `Europe/Zagreb`. The backend returns datetimes with an offset in
  Europe/Zagreb (DRF default with `TIME_ZONE`). Naive datetimes sent by the admin form are interpreted as Europe/Zagreb.
  The frontend formats every time with `timeZone: "Europe/Zagreb"` explicitly, so the browser's zone doesn't matter.
- **Default day schedule** (prefilled in the admin form, editable per challenge): selection 08:00–16:00, voting
  16:00–21:00, reveal 21:00.
- **Recommended set:** 4 AI options and 4 real images per challenge. The admin UI shows counters and warns outside
  3–5 / 3–6. The backend keeps the minimums (≥2 AI, ≥1 real).
- **Scoring is unchanged** (§0): player +1 per own pick accepted, juror +1 per correct vote on majority items,
  no_majority = no points.
- **Jury = random with rotation:** at voting start, candidates are the same as before (active, consented, **non-staff**,
  submitted this round or seen in the last 3 days). Jury size = `jury_size` if set, else `max(3, ceil(candidates / 2))`,
  capped at the candidate count. Pick order: fewest past jury memberships first, random among equals. Over several days
  this gives everyone a similar number of jury turns.
- **Admins don't play:** `is_staff` users can't submit (403 `"Administratori ne sudjeluju u igri."`), are never jury
  candidates, and are excluded from the leaderboard, rank, `scores/me` population and analytics `user_accuracy`. In the
  frontend, staff land on `/admin`, the bottom nav for staff shows only admin entries + Profil, and player routes redirect
  staff to `/admin`.

### Backend contract changes
- `Challenge.selection_starts_at` (datetime, required). Validation: `selection_starts_at < selection_ends_at < voting_ends_at`.
  `jury_size` becomes nullable (null = automatic). Backoffice create/update/list/detail include `selection_starts_at`.
- `game_advance` also opens drafts whose `selection_starts_at` has passed (draft → selection through `round_open`). If a
  draft is invalid (too few images), it logs a clear message and skips it; it doesn't crash the loop. The admin's
  "Pokreni odabir" button still opens a draft early.
- `GET /api/game/today/` adds:
  - `step: {key, deadline}` where `deadline` is an ISO datetime or null and `key` is one of:
    - `no_challenge`: nothing open and nothing scheduled
    - `upcoming`: next challenge is scheduled; `deadline` = its `selection_starts_at`
    - `select`: selection open, not submitted; `deadline` = `selection_ends_at`
    - `wait_voting`: submitted, selection still open; `deadline` = `selection_ends_at`
    - `jury`: voting, user is a juror with unvoted items; `deadline` = `voting_ends_at`
    - `wait_results`: voting and (not a juror, or juror done, or missed selection); `deadline` = `voting_ends_at`
    - `results`: the current challenge is revealed; `deadline` = null
    - `admin`: user is staff
  - `next_challenge: null | {date, title, selection_starts_at}`: the next scheduled draft, without image data.
  - `challenge` objects include `selection_starts_at`.
  Draft challenges and their images are still never visible to players.
- `GET /api/backoffice/dashboard/` adds `upcoming: [{date, challenge_id|null, title|null, status|null}]` for today plus
  the next 6 days, so the admin sees which days are still unprepared.
- `GET /api/backoffice/contents/` adds the filter `?unused=true`: content never used in any challenge.

### Frontend contract changes
- `lib/types.ts` / `lib/api.ts` follow the backend changes above.
- **Home (`/pocetna`), "Tvoj sljedeći korak":** one big card at the top driven by `step.key`. It has:
  - a 3-step tracker "1 Odabir → 2 Porota → 3 Rezultati" showing which phase the day is in, with text + icon per state
    (never colour alone);
  - one sentence saying exactly what to do now;
  - a live countdown to `deadline` plus the absolute time ("do 16:00");
  - at most one primary button (`select` → `/izazov`, `jury` → `/porota`, `results` → `/otkrivanje/[id]`).
  Waiting states say what happens next and when (e.g. "Porota glasa do 21:00. Rezultati u 21:00.").
  Everything else on the page (points, top 5) goes below the card. The bottom nav shows a dot with text for screen
  readers on Početna when an action is pending (`select` or `jury`).
- **Admin challenge form:** fields date, title, `selection_starts_at`, `selection_ends_at`, `voting_ends_at` (prefilled
  08:00 / 16:00 / 21:00 HR time for the chosen date), jury size (empty = "automatski"), and AI / real pickers with
  counters and the 4+4 recommendation. Every time is labelled "(HR vrijeme)". Drafts with a start time show the status
  "Zakazano — otvara se <dan> u 08:00". Add a "Kopiraj za sljedeći dan" action that prefills a new draft for date+1
  with the same times, without images.
- **Admin dashboard:** "Sljedećih 7 dana" list from `upcoming`; unprepared days are flagged with text and link to create.
- **Content manager:** filter "Neiskorištene" (`unused=true`) so the admin can see which images are still free.

### Iteration 2 addition: analytics for the professor's questions
The professor's feedback asks for "točnost prepoznavanja po sadržaju, koji su sadržaji prevarili većinu te uči li kroz dane
porota ili igrači". The backoffice `analytics/` response adds:
- `accuracy_by_day: [{date, votes, jury_accuracy, picks, fooled_share}]`, revealed rounds only, by challenge date
  (Europe/Zagreb), ascending. `jury_accuracy` = correct votes / votes (0–1 | null). `fooled_share` = player picks whose
  item was accepted / picks (0–1 | null).
- `learning: {first_day_accuracy, last_day_accuracy, users_improved, users_compared}`. Per user (non-staff) with votes
  on ≥2 different revealed days, compare their accuracy on their first and last voting day. `users_improved` counts
  users whose accuracy rose. The two day accuracies are averages over those users.
- `content_accuracy: [{content_id, image_url, origin, votes, correct_share, decision_correct_count, rounds}]` for every
  content voted on in revealed rounds, sorted by `correct_share` ascending (hardest first).
Frontend `/admin/analitika`: an "Učenje kroz dane" line/bar chart (jury_accuracy and fooled_share per day, with a data
table fallback), the learning summary in one sentence plus numbers, and a "Točnost po slici" list (2-column cards:
image, origin label, correct %, votes).
