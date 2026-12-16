"""Shared helpers for e2e.py and load.py: browser-like HTTP session (cookies + CSRF) and expectation maths."""

import io
import os
import random
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

import requests
from PIL import Image, ImageDraw



def require_env(name: str) -> str:
    """The value of a required environment variable; exits with a short message when it is missing."""
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} is not set. Set it explicitly (no default), so the scripts never hit the wrong stack.")
    return value


BASE = require_env("BASE_URL")


class Failure(AssertionError):
    pass


class Checks:
    """Collects assertions so a run reports every failure, not just the first."""

    def __init__(self) -> None:
        self.passed = 0
        self.failed: list[str] = []

    def ok(self, cond: bool, label: str, detail: object = "") -> bool:
        if cond:
            self.passed += 1
        else:
            self.failed.append(f"{label} {detail}")
            print(f"  FAIL {label} {detail}")
        return bool(cond)

    def summary(self) -> int:
        print(f"\n{self.passed} checks passed, {len(self.failed)} failed")
        for f in self.failed:
            print("  -", f)
        return 1 if self.failed else 0


class Sess:
    """One browser: cookie jar, CSRF header, JSON helpers. Never raises on HTTP errors; returns the response."""

    def __init__(self, email: str, base: str = BASE) -> None:
        self.email = email
        self.base = base
        self.s = requests.Session()
        self.me: dict | None = None
        self.statuses: list[int] = []
        self.latencies: list[float] = []

    def _headers(self, extra: dict | None = None) -> dict:
        h = {"Origin": self.base, "Referer": self.base + "/"}
        token = self.s.cookies.get("csrftoken")
        if token:
            h["X-CSRFToken"] = token
        h.update(extra or {})
        return h

    def req(self, method: str, path: str, **kw) -> requests.Response:
        t0 = time.perf_counter()
        r = self.s.request(method, self.base + path, headers=self._headers(kw.pop("headers", None)), timeout=60, **kw)
        self.latencies.append(time.perf_counter() - t0)
        self.statuses.append(r.status_code)
        return r

    def get(self, path: str, **kw) -> requests.Response:
        return self.req("GET", path, **kw)

    def post(self, path: str, json: dict | None = None, **kw) -> requests.Response:
        if "files" in kw or "data" in kw:
            return self.req("POST", path, **kw)
        return self.req("POST", path, json=json if json is not None else {}, **kw)

    def login(self, consent: bool = True) -> requests.Response:
        self.get("/api/auth/config/")
        r = self.post("/api/auth/dev-login/", {"email": self.email})
        if r.status_code == 200:
            self.me = r.json()
            if consent and not self.me["has_consented"]:
                self.me = self.post("/api/users/me/consent/").json()
        return r


def image_bytes(seed: int, fmt: str = "PNG") -> bytes:
    rng = random.Random(seed)
    img = Image.new("RGB", (320, 320), tuple(rng.randrange(256) for _ in range(3)))
    d = ImageDraw.Draw(img)
    for _ in range(12):
        x, y, r = rng.randrange(320), rng.randrange(320), rng.randrange(20, 120)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(rng.randrange(256) for _ in range(3)))
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def upload_content(admin: Sess, origin: str, title: str, seed: int) -> dict:
    r = admin.post(
        "/api/backoffice/contents/create/",
        data={"origin": origin, "title": title, "category": "test"},
        files={"image": (f"{title}.png", image_bytes(seed), "image/png")},
    )
    if r.status_code != 201:
        raise Failure(f"upload failed {r.status_code} {r.text[:200]}")
    return r.json()


def next_free_date(admin: Sess) -> datetime:
    """A day after every existing round (and after today), so a test round never clashes with the scheduler's days."""
    rows = admin.get("/api/backoffice/challenges/").json()
    last = max((datetime.strptime(r["date"], "%Y-%m-%d") for r in rows), default=datetime.now())
    return max(last + timedelta(days=1), datetime.now() + timedelta(days=1))


def challenge_create(admin: Sess, date: datetime, ai_ids: list[int], real_ids: list[int], **extra) -> dict:
    """A draft for `date` from the given images. Times default to the whole day; pass opens_at/closes_at to override."""
    r = admin.post("/api/backoffice/challenges/create/", {
        "date": date.strftime("%Y-%m-%d"), "title": f"QA {date:%Y-%m-%d}",
        "ai_option_ids": ai_ids, "real_content_ids": real_ids, **extra,
    })
    if r.status_code != 201:
        raise Failure(f"challenge create failed {r.status_code} {r.text[:300]}")
    return r.json()


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def compose_exec(*args: str, root: str) -> subprocess.CompletedProcess:
    """Run a command in the backend container of the compose project in COMPOSE_PROJECT_NAME (required)."""
    project = require_env("COMPOSE_PROJECT_NAME")
    return subprocess.run(
        ["docker", "compose", "-p", project, "exec", "-T", "backend", *args], cwd=root, capture_output=True, text=True
    )


def decide(accept: int, reject: int) -> str:
    if accept > reject:
        return "accepted"
    if reject > accept:
        return "rejected"
    return "no_majority"


def expected_points(items: dict[int, str], votes: dict[str, dict[int, str]], picks: dict[str, int]) -> tuple[dict, dict]:
    """items: item_id -> origin. votes: email -> {item_id: accept|reject}. picks: email -> item_id picked.

    Everyone who voted counts, finished or not. Returns (decisions per item, points per email {player, juror, total})
    by the PLAN rules."""
    counts = {i: [0, 0] for i in items}
    for v in votes.values():
        for i, d in v.items():
            counts[i][0 if d == "accept" else 1] += 1
    decisions = {i: decide(*c) for i, c in counts.items()}
    pts: dict[str, dict[str, int]] = {}
    for email in set(votes) | set(picks):
        player = 1 if picks.get(email) is not None and decisions.get(picks[email]) == "accepted" else 0
        juror = 0
        for i, d in votes.get(email, {}).items():
            if decisions[i] == "no_majority":
                continue
            truth = "accept" if items[i] == "real" else "reject"
            juror += d == truth
        pts[email] = {"player": player, "juror": juror, "total": player + juror}
    return decisions, pts


def wait_until(fn, timeout: float = 60, every: float = 1.0):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(every)
    return None


def judge_all(sess: Sess, cid: int, rng: random.Random, only: int | None = None) -> dict[int, str]:
    """Vote on the images of round `cid` in server order (all of them, or the first `only`). Returns item_id -> decision."""
    items = sess.get(f"/api/challenges/{cid}/jury/").json()["items"]
    mine: dict[int, str] = {}
    for it in items[:only]:
        d = rng.choice(["accept", "reject"])
        r = sess.post(f"/api/challenges/{cid}/jury/vote/", {"item_id": it["item_id"], "decision": d, "confidence": rng.choice([1, 2, 3, None])})
        if r.status_code != 201:
            raise Failure(f"vote failed {r.status_code} {r.text[:200]}")
        mine[it["item_id"]] = d
    return mine


def pick_random(sess: Sess, cid: int, rng: random.Random) -> int:
    """Pick one AI image after judging; returns the content id."""
    options = sess.get(f"/api/challenges/{cid}/options/").json()
    pick = rng.choice(options)["id"]
    r = sess.post(f"/api/challenges/{cid}/submit/", {"content_id": pick})
    if r.status_code != 201:
        raise Failure(f"submit failed {r.status_code} {r.text[:200]}")
    return pick
