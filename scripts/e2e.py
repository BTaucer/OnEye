"""End-to-end run against the real stack through the Next.js proxy.

    BASE_URL=<url of the test stack> COMPOSE_PROJECT_NAME=<its compose project> uv run --with requests --with pillow python scripts/e2e.py

Needs DEV_LOGIN=true and a seeded admin (core_seed). Creates its own users (e2e-*@oneye.local), images and rounds
(dated after the newest existing round); does not touch the seeded demo users. Re-runnable.
BASE_URL and COMPOSE_PROJECT_NAME are both required (no defaults). The `game_advance` check runs the command in the
backend container of that compose project; it must be the project that serves BASE_URL.
"""

import json
import random
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import (BASE, require_env, Checks, Sess, challenge_create, compose_exec, expected_points, iso, judge_all, next_free_date,
                    pick_random, upload_content, wait_until)

ROOT = str(Path(__file__).resolve().parent.parent)
C = Checks()
RUN = uuid.uuid4().hex[:6]
rng = random.Random(RUN)


def leaks(obj: object, *keys: str) -> list[str]:
    text = json.dumps(obj)
    return [k for k in keys if f'"{k}"' in text]


def main() -> int:
    require_env("COMPOSE_PROJECT_NAME")
    print(f"E2E against {BASE}, run {RUN}")
    anon = Sess("anon")
    r = anon.get("/api/auth/config/")
    C.ok(r.status_code == 200 and {"google_client_id", "dev_login_enabled", "invite_required"} <= set(r.json()), "auth/config", r.text[:100])
    C.ok("csrftoken" in anon.s.cookies, "csrf cookie set")
    C.ok(anon.get("/api/auth/me/").status_code == 401, "me anonymous -> 401")
    C.ok(anon.get("/api/game/today/").status_code == 401, "today anonymous -> 401")
    r = anon.req("POST", "/api/auth/dev-login/", json={"email": "x@oneye.local"}, headers={"X-CSRFToken": "bad"})
    C.ok(r.status_code == 403, "dev-login with bad CSRF -> 403", r.status_code)
    C.ok(anon.get("/media/does-not-exist.webp").status_code == 404, "media 404")

    # ---- admin + content upload through the proxy ----
    admin = Sess("admin@oneye.local")
    C.ok(admin.login().status_code == 200, "admin dev-login")
    if not admin.me["is_staff"]:
        print("admin@oneye.local is not staff: run core_seed first")
        return 1
    ais = [upload_content(admin, "ai", f"e2e-{RUN}-a{i}", rng.randrange(10**6)) for i in range(4)]
    reals = [upload_content(admin, "real", f"e2e-{RUN}-r{i}", rng.randrange(10**6)) for i in range(4)]
    C.ok(all(c["image_url"].startswith("/media/") for c in ais + reals), "uploads return /media urls")
    C.ok(all(c["served"] is False for c in ais + reals), "new uploads are not served yet", ais[0])
    img = anon.get(ais[0]["image_url"])
    C.ok(img.status_code == 200 and img.headers.get("content-type", "").startswith("image/"), "media image through the proxy", img.status_code)
    bad = admin.post("/api/backoffice/contents/create/", data={"origin": "ai", "title": "x", "category": ""},
                     files={"image": ("x.png", b"not an image", "image/png")})
    C.ok(bad.status_code == 400, "non-image upload rejected", bad.status_code)
    C.ok(any(c["id"] == ais[0]["id"] for c in admin.get("/api/backoffice/contents/").json()), "backoffice content list")
    r = admin.post(f"/api/backoffice/contents/{ais[0]['id']}/update/", {"title": f"e2e-{RUN}-a0b", "category": "x", "origin": "ai"})
    C.ok(r.status_code == 200 and r.json()["title"].endswith("a0b"), "content update returns object", r.text[:100])

    # ---- players ----
    emails = [f"e2e-{RUN}-p{i}@oneye.local" for i in range(6)]
    players = {e: Sess(e) for e in emails}
    for e, s in players.items():
        r = s.login(consent=False)
        C.ok(r.status_code == 200 and r.json()["nickname"], f"login {e}")
    p0 = players[emails[0]]
    C.ok(p0.get("/api/game/today/").status_code == 403, "today before consent -> 403")
    for s in players.values():
        r = s.post("/api/users/me/consent/")
        C.ok(r.status_code == 200 and r.json()["has_consented"], "consent")
    r = p0.post("/api/users/me/update/", {"nickname": f"Nick{RUN}"})
    C.ok(r.status_code == 200, "nickname update")
    p0.me = r.json()

    # ---- the round: only date, title and images; times default to the whole day ----
    date = next_free_date(admin)
    ch = challenge_create(admin, date, [c["id"] for c in ais], [c["id"] for c in reals])
    cid = ch["id"]
    C.ok(ch["status"] == "draft" and set(ch["ai_option_ids"]) == {c["id"] for c in ais}, "challenge create detail", ch.get("status"))
    C.ok(ch["opens_at"].startswith(f"{date:%Y-%m-%d}T00:00:00") and ch["closes_at"].startswith(f"{date + timedelta(days=1):%Y-%m-%d}T00:00:00"),
         "times default to the whole day (00:00 to 00:00)", (ch["opens_at"], ch["closes_at"]))
    C.ok(ch["opens_at"].endswith(("+01:00", "+02:00")), "datetimes carry the Europe/Zagreb offset", ch["opens_at"])
    C.ok("jury_size" not in ch and "selection_starts_at" not in ch, "no jury_size / phase times any more")
    after = admin.get("/api/backoffice/contents/").json()
    C.ok(all(c["served"] for c in after if c["id"] in {x["id"] for x in ais + reals}), "contents of a challenge are marked served")
    C.ok(p0.get(f"/api/challenges/{cid}/jury/").status_code in (400, 403, 404), "draft hidden from players")
    r = admin.post(f"/api/backoffice/challenges/{cid}/update/", {"title": "QA renamed"})
    C.ok(r.status_code == 200 and r.json()["title"] == "QA renamed", "draft update partial")
    C.ok(admin.post(f"/api/backoffice/challenges/{cid}/start-voting/").status_code == 404, "start-voting is gone")
    r = admin.post(f"/api/backoffice/challenges/{cid}/open/")
    C.ok(r.status_code == 200 and r.json()["status"] == "open", "open", r.text[:120])
    C.ok(admin.post(f"/api/backoffice/challenges/{cid}/update/", {"title": "again"}).status_code == 400, "update after open refused")
    C.ok(p0.post(f"/api/backoffice/challenges/{cid}/close/").status_code == 403, "player on backoffice -> 403")
    detail = admin.get(f"/api/backoffice/challenges/{cid}/").json()
    item_origin = {it["item_id"]: it["origin"] for it in detail["items"]}
    content_item = {it["content_id"]: it["item_id"] for it in detail["items"]}
    C.ok(len(item_origin) == 8 and sorted(item_origin.values()) == ["ai"] * 4 + ["real"] * 4, "8 jury items: 4 ai + 4 real", item_origin)

    # admins don't play
    r = admin.post(f"/api/challenges/{cid}/submit/", {"content_id": ais[0]["id"]})
    C.ok(r.status_code == 403 and r.json()["message"] == "Administratori ne sudjeluju u igri.", "submit as admin -> 403", r.text[:120])
    td = admin.get("/api/game/today/").json()
    C.ok(td["step"] == {"key": "admin", "deadline": None} and td["progress"] is None, "admin step", td["step"])
    C.ok(admin.get(f"/api/challenges/{cid}/jury/").status_code == 403, "jury as admin -> 403")
    C.ok(admin.get(f"/api/challenges/{cid}/options/").status_code == 403, "options as admin -> 403")
    C.ok(admin.get(f"/api/challenges/{cid}/my-result/").status_code == 403, "my-result as admin -> 403")
    up = admin.get("/api/backoffice/dashboard/").json()
    C.ok(len(up["upcoming"]) == 7 and {"date", "challenge_id", "title", "status", "auto"} <= set(up["upcoming"][0]), "dashboard upcoming has 7 days")
    C.ok({"ai", "real", "ai_total", "real_total", "days"} <= set(up["pool"]), "dashboard pool", up["pool"])
    C.ok(admin.get("/api/backoffice/contents/?unused=true").status_code == 200, "contents unused filter")

    # ---- the player flow: judge all 8, pick, own result ----
    votes: dict[str, dict[int, str]] = {}
    picks: dict[str, int] = {}
    pick_content: dict[str, int] = {}
    skip_pick = emails[4]  # judges everything, never picks
    partial = emails[5]  # judges 5 of 8 and stops
    for e, s in players.items():
        t = s.get("/api/game/today/")
        td = t.json()
        C.ok(t.status_code == 200 and td["challenge"]["id"] == cid and td["challenge"]["status"] == "open", "today = the new round", td.get("challenge"))
        C.ok(td["step"]["key"] == "vote" and td["step"]["deadline"] == td["challenge"]["closes_at"], "step vote, deadline = closes_at", td["step"])
        C.ok(td["progress"] == {"voted": 0, "total": 8}, "progress 0/8", td["progress"])
        C.ok(not leaks(td, "origin", "content_id", "is_juror", "jury_progress", "tasks"), "today has no origin and no old fields")
        s.post("/api/analytics/events/", {"event": "app_open"})
        s.post("/api/analytics/events/", {"event": "challenge_view", "challenge_id": cid})
        for path in (f"/api/challenges/{cid}/options/", f"/api/challenges/{cid}/my-result/"):
            C.ok(s.get(path).status_code == 400, f"{path.split('/')[-2]} before judging -> 400")
        r = s.post(f"/api/challenges/{cid}/submit/", {"content_id": ais[1]["id"]})
        C.ok(r.status_code == 400 and r.json()["message"] == "Najprije ocijeni sve slike.", "submit before judging -> 400", r.text[:100])
        jb = s.get(f"/api/challenges/{cid}/jury/")
        body = jb.json()
        C.ok(jb.status_code == 200 and body["total"] == 8 and body["voted"] == 0 and {i["item_id"] for i in body["items"]} == set(item_origin), "jury has all 8 items")
        C.ok(not leaks(body, "origin", "content_id", "title", "decision"), "jury has no origin/content ids")
        order = [i["item_id"] for i in body["items"]]
        votes[e] = judge_all(s, cid, rng, only=5 if e == partial else None)
        first = next(iter(votes[e]))
        C.ok(s.post(f"/api/challenges/{cid}/jury/vote/", {"item_id": first, "decision": "accept"}).status_code == 400, "double vote refused")
        C.ok(s.get(f"/api/challenges/{cid}/jury/").json()["items"][0]["item_id"] == order[0], "item order is stable")
        td = s.get("/api/game/today/").json()
        if e == partial:
            C.ok(td["step"]["key"] == "vote" and td["progress"] == {"voted": 5, "total": 8}, "partial: still step vote 5/8", td["progress"])
            C.ok(s.get(f"/api/challenges/{cid}/options/").status_code == 400, "partial: options refused")
            continue
        C.ok(td["step"]["key"] == "pick" and td["progress"] == {"voted": 8, "total": 8}, "after 8 votes: step pick", td["step"])
        C.ok(not leaks(td, "origin"), "today (pick) no origin")
        o = s.get(f"/api/challenges/{cid}/options/")
        C.ok(o.status_code == 200 and {x["id"] for x in o.json()} == {c["id"] for c in ais} and not leaks(o.json(), "origin", "title"), "options = the 4 AI images", o.text[:100])
        C.ok(s.get(f"/api/challenges/{cid}/my-result/").status_code == 400, "my-result before pick -> 400")
        if e == skip_pick:
            continue
        C.ok(s.post(f"/api/challenges/{cid}/submit/", {"content_id": reals[0]["id"]}).status_code in (400, 404), "picking a real image refused")
        pick_content[e] = pick_random(s, cid, rng)
        picks[e] = content_item[pick_content[e]]
        C.ok(s.post(f"/api/challenges/{cid}/submit/", {"content_id": pick_content[e]}).status_code == 400, "second pick refused")
        td = s.get("/api/game/today/").json()
        C.ok(td["step"]["key"] == "done" and td["my_submission"]["content_id"] == pick_content[e], "step done after pick", td["step"])
        mr = s.get(f"/api/challenges/{cid}/my-result/")
        mb = mr.json()
        C.ok(mr.status_code == 200 and mb["total"] == 8 and set(mb["items"][0]) == {"item_id", "image_url", "origin", "my_vote", "my_vote_correct", "i_submitted"}, "my-result shape", mr.text[:150])
        truth = {i: ("accept" if item_origin[i] == "real" else "reject") for i in item_origin}
        C.ok(all(it["origin"] == item_origin[it["item_id"]] and it["my_vote"] == votes[e][it["item_id"]]
                 and it["my_vote_correct"] == (votes[e][it["item_id"]] == truth[it["item_id"]]) for it in mb["items"]), "my-result origin, vote, correctness")
        C.ok(mb["correct"] == sum(votes[e][i] == truth[i] for i in votes[e]) and sum(it["i_submitted"] for it in mb["items"]) == 1, "my-result correct count and one pick")
        C.ok(not leaks(mb, "content_id", "accept_count", "reject_count", "decision"), "my-result has no counts")
        C.ok(s.get(f"/api/challenges/{cid}/reveal/").status_code in (400, 403, 404), "reveal while open refused")
    C.ok(players[emails[1]].post(f"/api/challenges/{cid}/submit/", {"content_id": 999999}).status_code in (400, 404), "invalid content refused")

    # report
    jr = emails[0]
    r = players[jr].post(f"/api/challenges/{cid}/jury/report/", {"item_id": next(iter(votes[jr])), "reason": "Neprimjeren sadržaj"})
    C.ok(r.status_code == 201, "report 201", r.text[:100])
    mine = [x for x in admin.get("/api/backoffice/reports/").json() if x["challenge_id"] == cid]
    C.ok(len(mine) == 1 and mine[0]["status"] == "open" and mine[0]["content_image_url"].startswith("/media/"), "admin reports list", mine[:1])
    r = admin.post(f"/api/backoffice/reports/{mine[0]['id']}/resolve/", {"remove_content": False})
    C.ok(r.status_code == 200 and r.json()["status"] == "resolved", "resolve report")
    detail = admin.get(f"/api/backoffice/challenges/{cid}/").json()
    C.ok(sum(j["voted"] for j in detail["jurors"]) == sum(len(v) for v in votes.values()), "backoffice votes == cast votes")
    C.ok(len(detail["jurors"]) == 6 and not leaks(detail, "email"), "jurors = everyone who voted, no email")
    dash = admin.get("/api/backoffice/dashboard/").json()["challenge"]
    C.ok(dash["id"] == cid and dash["submissions"] == len(picks) and dash["jurors_total"] == 6 and dash["jurors_done"] == 5, "dashboard counts", dash)
    before = {e: s.get("/api/scores/me/").json() for e, s in players.items()}

    # ---- close: reveal and points ----
    r = admin.post(f"/api/backoffice/challenges/{cid}/close/")
    C.ok(r.status_code == 200 and r.json()["status"] == "revealed", "close -> revealed", r.text[:120])
    C.ok(admin.post(f"/api/backoffice/challenges/{cid}/close/").status_code == 200, "close idempotent")
    C.ok(admin.post(f"/api/backoffice/challenges/{cid}/open/").status_code == 400, "a revealed round cannot be opened again")
    decisions, pts = expected_points(item_origin, votes, picks)
    other_open = any(c["status"] == "open" for c in admin.get("/api/backoffice/challenges/").json())
    board_body = p0.get("/api/scores/leaderboard/").json()
    C.ok(set(board_body) == {"month", "is_previous_month", "rows"}, "leaderboard shape", list(board_body))
    board = board_body["rows"]
    C.ok(admin.me["nickname"] not in {x["nickname"] for x in board}, "admin not on the leaderboard")
    for e, s in players.items():
        r = s.get(f"/api/challenges/{cid}/reveal/")
        C.ok(r.status_code == 200, f"reveal {e}", r.text[:100])
        rv = r.json()
        by_id = {i["item_id"]: i for i in rv["items"]}
        C.ok(set(by_id) == set(item_origin), "reveal lists all items")
        for iid, it in by_id.items():
            C.ok(it["origin"] == item_origin[iid], "reveal origin correct")
            exp_c = [sum(1 for v in votes.values() if v.get(iid) == "accept"), sum(1 for v in votes.values() if v.get(iid) == "reject")]
            C.ok([it["accept_count"], it["reject_count"]] == exp_c and it["decision"] == decisions[iid], "decision/counts match votes", (it, exp_c, decisions[iid]))
            C.ok(it["i_submitted"] == (picks.get(e) == iid), "i_submitted")
            C.ok(it["my_vote"] == votes.get(e, {}).get(iid), "my_vote")
        exp = pts.get(e, {"player": 0, "juror": 0, "total": 0})
        C.ok(rv["my_points"] == exp, f"points for {e}", (rv["my_points"], exp))
        sc = s.get("/api/scores/me/").json()
        C.ok(sc["total_points"] - before[e]["total_points"] == exp["total"], "scores/me delta", (sc, before[e], exp))
        mr = s.get(f"/api/challenges/{cid}/my-result/")
        if e in picks:
            C.ok(mr.status_code == 200, "my-result also works on a revealed round", mr.status_code)
        s.post("/api/analytics/events/", {"event": "reveal_view", "challenge_id": cid})
    lb = p0.get("/api/scores/leaderboard/")
    lbj = lb.json()["rows"]
    round_month = f"{date:%Y-%m}"
    monthly = lb.json()["month"] == round_month  # the round is dated after today: it may fall in a later month
    C.ok(lb.status_code == 200 and (len([x for x in lbj if x["is_me"]]) == 1 or not monthly) and not leaks(lbj, "email"), "leaderboard has me, no email")
    C.ok(all((lbj[i]["rank"] == lbj[i - 1]["rank"]) == (lbj[i]["points"] == lbj[i - 1]["points"]) for i in range(1, len(lbj))), "leaderboard ordered, ties share rank")
    by_nick = {x["nickname"]: x for x in lbj}
    for e, s in players.items():
        row = by_nick.get(s.me["nickname"])
        sc = s.get("/api/scores/me/").json()
        if monthly:
            C.ok(row is not None and row["points"] == sc["total_points"], f"leaderboard points == scores/me {e}", (row, sc))
        td = s.get("/api/game/today/").json()
        C.ok(td["rank"] == sc["rank"] and td["total_points"] == sc["total_points"], "today rank/points == scores/me")
        C.ok(td["last_revealed_challenge_id"] == cid, "last_revealed_challenge_id", td["last_revealed_challenge_id"])
        # the scheduler's own round of today may still be open: it is then the newest open round and wins over this one
        C.ok(td["step"]["key"] in ("results", "upcoming") or other_open, "step after close", td["step"])
        C.ok(any(h["id"] == cid and h["my_points"] == pts.get(e, {"total": 0})["total"] for h in s.get("/api/challenges/history/").json()), "history entry")
    C.ok(len(p0.get("/api/game/today/").json()["leaderboard_top"]) <= 5, "leaderboard_top <= 5")
    daily = p0.get("/api/scores/leaderboard/today/").json()
    C.ok(set(daily) == {"challenge_id", "finished", "required", "rows"} and daily["required"] == 5, "daily board shape", daily)
    C.ok(len(daily["rows"]) == 0 or (daily["finished"] >= 5 and len(daily["rows"]) == daily["finished"]), "daily rows only after 5 finished", daily)
    C.ok(not leaks(daily, "email", "origin"), "daily board has no email or origin")

    # adjustment
    victim = players[emails[2]]
    uid = next(u["id"] for u in admin.get("/api/backoffice/users/").json() if u["email"] == victim.email)
    b = victim.get("/api/scores/me/").json()["total_points"]
    r = admin.post(f"/api/backoffice/users/{uid}/adjust-points/", {"challenge_id": cid, "points": 7, "reason": "e2e test"})
    C.ok(r.status_code == 201 and r.json()["points"] == b + 7, "adjust-points response", r.text[:120])
    C.ok(victim.get("/api/scores/me/").json()["total_points"] == b + 7, "adjustment visible in scores")
    C.ok(admin.post(f"/api/backoffice/users/{uid}/adjust-points/", {"challenge_id": cid, "points": 1, "reason": ""}).status_code == 400, "adjust needs reason")
    st = admin.get(f"/api/backoffice/users/{uid}/stats/").json()
    C.ok(set(st) >= {"points", "challenges_played"} and st["points"] == b + 7, "user stats", st)

    # backoffice reads
    row = next(x for x in admin.get("/api/backoffice/challenges/").json() if x["id"] == cid)
    C.ok(row["submissions"] == len(picks) and row["votes"] == sum(len(v) for v in votes.values()) and row["status"] == "revealed"
         and row["jurors"] == 6 and "opens_at" in row and "closes_at" in row, "challenge list row", row)
    users = admin.get("/api/backoffice/users/").json()
    C.ok(len(users) >= 7 and {"id", "nickname", "email", "is_staff", "is_active"} <= set(users[0]), "users list")
    an = admin.get("/api/backoffice/analytics/")
    C.ok(an.status_code == 200, "analytics 200", an.text[:200])
    an = an.json()
    C.ok({"participation_by_day", "detection_accuracy", "items", "user_accuracy", "most_fooling", "accuracy_by_day", "learning", "content_accuracy"} <= set(an), "analytics keys", sorted(an))
    C.ok(any(d["submissions"] >= len(picks) for d in an["participation_by_day"]), "analytics participation has the round", an["participation_by_day"][-3:])
    C.ok(not leaks(an["user_accuracy"], "email") and all(len(u["pseudonym"]) == 36 for u in an["user_accuracy"]), "analytics uses pseudonyms")
    for table in ("votes", "submissions", "events", "scores"):
        r = admin.get(f"/api/backoffice/analytics/export/?table={table}")
        C.ok(r.status_code == 200 and "text/csv" in r.headers.get("content-type", "") and "@oneye.local" not in r.text, f"csv {table}", r.status_code)
        if table == "votes":
            C.ok(len(r.text.strip().splitlines()) - 1 >= sum(len(v) for v in votes.values()), "csv votes rows")
    C.ok(admin.get("/api/backoffice/analytics/export/?table=nope").status_code == 400, "csv unknown table 400")
    C.ok(p0.get("/api/backoffice/analytics/").status_code == 403, "analytics for player -> 403")

    # ban, logout, delete
    bemail = f"e2e-{RUN}-banned@oneye.local"
    b = Sess(bemail)
    b.login()
    bid = next(u["id"] for u in admin.get("/api/backoffice/users/").json() if u["email"] == bemail)
    r = admin.post(f"/api/backoffice/users/{bid}/ban/")
    C.ok(r.status_code == 200 and r.json()["is_active"] is False, "ban", r.text[:100])
    C.ok(b.get("/api/auth/me/").status_code in (401, 403), "banned session rejected")
    C.ok(Sess(bemail).login().status_code == 403, "banned cannot log in")
    r = admin.post(f"/api/backoffice/users/{bid}/unban/")
    C.ok(r.status_code == 200 and r.json()["is_active"] is True, "unban")
    C.ok(Sess(bemail).login().status_code == 200, "unbanned can log in")
    C.ok(admin.post(f"/api/backoffice/users/{next(u['id'] for u in users if u['email'] == 'admin@oneye.local')}/ban/").status_code == 400, "cannot ban self")
    s = players[emails[3]]
    C.ok(s.post("/api/auth/logout/").status_code == 204, "logout 204")
    C.ok(s.get("/api/auth/me/").status_code == 401, "me after logout -> 401")
    d = Sess(f"e2e-{RUN}-del@oneye.local")
    d.login()
    C.ok(d.post("/api/users/me/delete/").status_code == 204, "delete account")
    C.ok(d.get("/api/auth/me/").status_code == 401, "deleted session gone")

    # ---- game_advance by time: open at opens_at, close at closes_at ----
    adv_ais = [upload_content(admin, "ai", f"e2e-{RUN}-t{i}", rng.randrange(10**6)) for i in range(2)]
    adv_real = [upload_content(admin, "real", f"e2e-{RUN}-tr", rng.randrange(10**6))]
    now = datetime.now(timezone.utc)
    adv = challenge_create(admin, next_free_date(admin), [c["id"] for c in adv_ais], [c["id"] for c in adv_real],
                           opens_at=iso(now + timedelta(seconds=10)), closes_at=iso(now + timedelta(seconds=25)))
    aid = adv["id"]

    def status() -> str:
        return admin.get(f"/api/backoffice/challenges/{aid}/").json()["status"]

    def run_advance() -> None:
        compose_exec("uv", "run", "manage.py", "game_advance", root=ROOT)

    run_advance()
    C.ok(status() == "draft", "game_advance before opens_at changes nothing", status())
    time.sleep(max(0, (now + timedelta(seconds=11) - datetime.now(timezone.utc)).total_seconds()))
    run_advance()
    C.ok(status() in ("open", "revealed"), "game_advance opens a draft after opens_at", status())
    time.sleep(max(0, (now + timedelta(seconds=26) - datetime.now(timezone.utc)).total_seconds()))
    run_advance()
    C.ok(wait_until(lambda: status() == "revealed", 10), "game_advance closes an open round after closes_at", status())
    C.ok(p0.get(f"/api/challenges/{aid}/reveal/").status_code == 200, "advanced round reveal readable")

    five = [(s.email, c) for s in [anon, admin, *players.values()] for c in s.statuses if c >= 500]
    C.ok(not five, "no 5xx responses", five[:5])
    return C.summary()


if __name__ == "__main__":
    sys.exit(main())
