"""Multi-user stability run through the Next.js proxy.

    uv run --with requests --with pillow python scripts/load.py [--users 30] [--days 3] 

The target stack is BASE_URL and its compose project is COMPOSE_PROJECT_NAME; both are required, no defaults (used
to back-date activity through a Django shell).

Day 1 .. N: ~`users` fresh accounts play a full round concurrently (threads): login, consent, judge 8 images, pick, own
result, close, reveal. A few players stop after 5 votes (their votes still count). Checks: no 5xx, race conditions (parallel double submit / double vote -> exactly one wins),
counts (submissions, votes, per-item tallies) and points equal a hand computation, leaderboard == sum of rounds,
analytics per round and per day. Prints request latency percentiles (metrics collection).
"""

import argparse
import random
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import common
from common import Checks, Sess, require_env, challenge_create, compose_exec, expected_points, judge_all, next_free_date, pick_random, upload_content

ROOT = Path(__file__).resolve().parent.parent
C = Checks()
RUN = uuid.uuid4().hex[:6]
rng = random.Random(RUN)
ALL: list[Sess] = []


def parallel(fn, items, workers: int):
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, items))


def backdate(cid: int, day: datetime) -> None:
    """Move the round's activity to its own calendar day so participation_by_day shows several days."""
    code = (
        "from datetime import datetime;from django.utils import timezone;"
        "from apps.challenges.models import Submission;from apps.juries.models import Vote;from apps.analytics.models import ActivityEvent;"
        f"t=timezone.make_aware(datetime({day.year},{day.month},{day.day},12,0));"
        f"Submission.objects.filter(challenge_id={cid}).update(created_at=t);"
        f"Vote.objects.filter(item__challenge_id={cid}).update(created_at=t);"
        f"ActivityEvent.objects.filter(challenge_id={cid}).update(created_at=t)"
    )
    done = compose_exec("uv", "run", "manage.py", "shell", "-c", code, root=str(ROOT))
    assert done.returncode == 0, done.stderr[-300:]


def play_day(admin: Sess, users: list[Sess], ai: list[dict], real: list[dict], date: datetime, participate: float) -> dict:
    ch = challenge_create(admin, date, [c["id"] for c in ai], [c["id"] for c in real])
    cid = ch["id"]
    assert admin.post(f"/api/backoffice/challenges/{cid}/open/").status_code == 200
    r = admin.post(f"/api/challenges/{cid}/submit/", {"content_id": ai[0]["id"]})
    C.ok(r.status_code == 403, "admins don't play: submit as admin -> 403", r.status_code)
    detail = admin.get(f"/api/backoffice/challenges/{cid}/").json()
    item_origin = {i["item_id"]: i["origin"] for i in detail["items"]}
    content_item = {i["content_id"]: i["item_id"] for i in detail["items"]}
    players = [u for u in users if rng.random() < participate]
    stoppers = {u.email for u in players[-3:]}  # these judge 5 of 8 and never pick: their votes still count
    votes: dict[str, dict[int, str]] = {}
    picks: dict[str, int] = {}

    def play(u: Sess):
        assert u.get("/api/game/today/").status_code == 200
        u.post("/api/analytics/events/", {"event": "challenge_view", "challenge_id": cid})
        votes[u.email] = judge_all(u, cid, rng, only=5 if u.email in stoppers else None)
        if u.email in stoppers:
            return
        content = pick_random(u, cid, rng)
        picks[u.email] = content_item[content]

    parallel(play, players, len(users))
    C.ok(all(len(v) == (5 if e in stoppers else len(item_origin)) for e, v in votes.items()), "all votes stored")

    # race: a finished player submits 6 times in parallel -> already has one -> all refused (400), never 5xx
    p = next(u for u in players if u.email in picks)
    rs = parallel(lambda _: p.post(f"/api/challenges/{cid}/submit/", {"content_id": next(c for c, i in content_item.items() if i == picks[p.email])}).status_code, range(6), 6)
    C.ok(all(c == 400 for c in rs), "parallel duplicate submits refused", rs)
    # race on a fresh user: judge 8, then 6 parallel picks -> exactly one 201
    fresh = Sess(f"load-{RUN}-race{cid}@oneye.local")
    fresh.login()
    ALL.append(fresh)
    # 6 parallel votes on the same image -> exactly one 201
    first = fresh.get(f"/api/challenges/{cid}/jury/").json()["items"][0]["item_id"]
    rs = parallel(lambda _: fresh.post(f"/api/challenges/{cid}/jury/vote/", {"item_id": first, "decision": "accept"}).status_code, range(6), 6)
    C.ok(sorted(rs) == [201] + [400] * 5, "parallel vote race -> exactly one 201", rs)
    votes[fresh.email] = {first: "accept"}
    for it in fresh.get(f"/api/challenges/{cid}/jury/").json()["items"]:
        if it["item_id"] != first:
            d = rng.choice(["accept", "reject"])
            C.ok(fresh.post(f"/api/challenges/{cid}/jury/vote/", {"item_id": it["item_id"], "decision": d}).status_code == 201, "vote 201")
            votes[fresh.email][it["item_id"]] = d
    pick = rng.choice(admin_options(admin, cid, fresh))
    rs = parallel(lambda _: fresh.post(f"/api/challenges/{cid}/submit/", {"content_id": pick}).status_code, range(6), 6)
    C.ok(sorted(rs) == [201] + [400] * 5, "parallel pick race -> exactly one 201", rs)
    players.append(fresh)
    picks[fresh.email] = content_item[pick]

    total_votes = sum(len(v) for v in votes.values())
    row = next(x for x in admin.get("/api/backoffice/challenges/").json() if x["id"] == cid)
    C.ok(row["votes"] == total_votes and row["submissions"] == len(picks) and row["jurors"] == len(votes), "challenge list counts == cast", (row, total_votes))

    r = admin.post(f"/api/backoffice/challenges/{cid}/close/")
    C.ok(r.status_code == 200 and r.json()["status"] == "revealed", "close", r.text[:100])
    decisions, pts = expected_points(item_origin, votes, picks)

    def reveal(u: Sess):
        rv = u.get(f"/api/challenges/{cid}/reveal/").json()
        C.ok(rv["my_points"] == pts[u.email], "reveal points == hand computation", (u.email, rv["my_points"], pts[u.email]))
        for it in rv["items"]:
            a = sum(1 for v in votes.values() if v.get(it["item_id"]) == "accept")
            b = sum(1 for v in votes.values() if v.get(it["item_id"]) == "reject")
            C.ok((it["accept_count"], it["reject_count"], it["decision"]) == (a, b, decisions[it["item_id"]]), "item tally", it["item_id"])
        u.post("/api/analytics/events/", {"event": "reveal_view", "challenge_id": cid})

    parallel(reveal, players, len(users))
    an = admin.get(f"/api/backoffice/analytics/?challenge_id={cid}").json()
    C.ok(sum(d["submissions"] for d in an["participation_by_day"]) == len(picks), "analytics submissions per round", an["participation_by_day"])
    C.ok(sum(d["votes"] for d in an["participation_by_day"]) == total_votes, "analytics votes per round")
    backdate(cid, date)
    print(f"  round {cid} {date:%Y-%m-%d}: {len(players)} players, {len(picks)} picks, {total_votes} votes, items {len(item_origin)}")
    return {"cid": cid, "date": date, "pts": {e: v["total"] for e, v in pts.items()}, "n": len(picks), "votes": total_votes, "voters": set(votes)}


def admin_options(admin: Sess, cid: int, user: Sess) -> list[int]:
    return [o["id"] for o in user.get(f"/api/challenges/{cid}/options/").json()]


def main() -> int:
    require_env("COMPOSE_PROJECT_NAME")
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=30)
    ap.add_argument("--days", type=int, default=3)
    a = ap.parse_args()
    print(f"Load run {RUN}: {a.users} users, {a.days} day(s) against {common.BASE}")
    t_start = time.perf_counter()
    admin = Sess("admin@oneye.local")
    admin.login()
    if not admin.me["is_staff"]:
        print("run core_seed first")
        return 1
    ALL.append(admin)
    ai = [upload_content(admin, "ai", f"load-{RUN}-a{i}", rng.randrange(10**6)) for i in range(5)]
    real = [upload_content(admin, "real", f"load-{RUN}-r{i}", rng.randrange(10**6)) for i in range(4)]
    users = [Sess(f"load-{RUN}-{n}@oneye.local") for n in range(a.users)]
    parallel(lambda u: u.login(), users, a.users)
    C.ok(all(u.me and u.me["has_consented"] for u in users), "all users logged in + consented")
    ALL.extend(users)
    start_date = next_free_date(admin)
    rounds = []
    for d in range(a.days):
        rounds.append(play_day(admin, users, ai, real, start_date + timedelta(days=d), 1.0 if d == 0 else 0.7))

    # all-time scores/me == sum of per-round expectations; the (monthly) leaderboard == the rounds dated in its month
    expected = {u.email: sum(r["pts"].get(u.email, 0) for r in rounds) for u in users}
    board = users[0].get("/api/scores/leaderboard/").json()
    in_month = {u.email: sum(r["pts"].get(u.email, 0) for r in rounds if f"{r['date']:%Y-%m}" == board["month"]) for u in users}
    lb = {x["nickname"]: x for x in board["rows"]}
    bad = 0
    for u in users:
        row = lb.get(u.me["nickname"])
        sc = u.get("/api/scores/me/").json()
        month_ok = (row is None and in_month[u.email] == 0) or (row is not None and row["points"] == in_month[u.email])
        if not (sc["total_points"] == expected[u.email] and month_ok):
            bad += 1
            print("  mismatch", u.email, expected[u.email], in_month[u.email], sc, row)
    C.ok(bad == 0, "cumulative leaderboard/scores == sum of rounds", bad)
    # played = submitted or voted in the round
    played = {u.email: sum(u.email in r["voters"] for r in rounds) for u in users}
    C.ok(all(u.get("/api/scores/me/").json()["challenges_played"] == played[u.email] for u in users), "challenges_played == rounds played")
    hist = users[1].get("/api/challenges/history/").json()
    C.ok(all(any(h["id"] == r["cid"] for h in hist) for r in rounds), "history lists all rounds")
    an = admin.get("/api/backoffice/analytics/").json()
    by_day = {d["date"]: d for d in an["participation_by_day"]}
    for r in rounds:
        d = by_day.get(r["date"].strftime("%Y-%m-%d"))
        C.ok(d is not None and d["submissions"] == r["n"] and d["votes"] == r["votes"], f"analytics participation_by_day {r['date']:%Y-%m-%d}", d)
    for t in ("votes", "submissions", "events", "scores"):
        C.ok(admin.get(f"/api/backoffice/analytics/export/?table={t}").status_code == 200, f"export {t}")

    # metrics
    lat = sorted(x for s in ALL for x in s.latencies)
    codes = [c for s in ALL for c in s.statuses]
    five = sum(1 for c in codes if c >= 500)
    wall = time.perf_counter() - t_start
    C.ok(five == 0, "no 5xx responses", five)
    pct = lambda p: lat[min(len(lat) - 1, int(len(lat) * p))] * 1000
    print(f"\nMetrics: {len(lat)} requests in {wall:.1f}s ({len(lat)/wall:.1f} req/s), latency ms p50={pct(.5):.0f} p95={pct(.95):.0f} "
          f"p99={pct(.99):.0f} max={lat[-1]*1000:.0f} mean={statistics.mean(lat)*1000:.0f}; 4xx={sum(1 for c in codes if 400 <= c < 500)} 5xx={five}")
    return C.summary()


if __name__ == "__main__":
    sys.exit(main())
