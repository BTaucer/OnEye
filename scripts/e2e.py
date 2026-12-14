"""End-to-end run against the real stack through the Next.js proxy (default http://localhost:3000).

    uv run --with requests --with pillow python scripts/e2e.py

Needs DEV_LOGIN=true. Creates its own users (e2e-*@oneye.local), images and rounds (dates after the newest
existing round); it does not touch the seeded demo users. Re-runnable. Run the stack fresh + core_seed afterwards
if the demo leaderboard should be clean.
"""

import json
import random
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import (BASE, Checks, Sess, challenge_create, expected_points, image_bytes, iso, next_free_date,
                    upload_content, wait_until)

ROOT = Path(__file__).resolve().parent.parent
C = Checks()
RUN = uuid.uuid4().hex[:6]
rng = random.Random(RUN)


def leaks(obj: object, *keys: str) -> list[str]:
    text = json.dumps(obj)
    return [k for k in keys if f'"{k}"' in text]


def main() -> int:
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
    r = admin.post("/api/users/me/consent/")
    # admin is staff? seed promotes it; e2e requires it
    if not admin.me["is_staff"]:
        print("admin@oneye.local is not staff: run core_seed first")
        return 1
    ais = [upload_content(admin, "ai", f"e2e-{RUN}-a{i}", rng.randrange(10**6)) for i in range(4)]
    reals = [upload_content(admin, "real", f"e2e-{RUN}-r{i}", rng.randrange(10**6)) for i in range(3)]
    C.ok(all(c["image_url"].startswith("/media/") for c in ais + reals), "uploads return /media urls")
    img = anon.get(ais[0]["image_url"])
    C.ok(img.status_code == 200 and img.headers.get("content-type", "").startswith("image/"), "media image through :3000", img.status_code)
    bad = admin.post("/api/backoffice/contents/create/", data={"origin": "ai", "title": "x", "category": ""},
                     files={"image": ("x.png", b"not an image", "image/png")})
    C.ok(bad.status_code == 400, "non-image upload rejected", bad.status_code)
    lst = admin.get("/api/backoffice/contents/").json()
    C.ok(any(c["id"] == ais[0]["id"] for c in lst), "backoffice content list")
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

    # round: dated after every existing round; jury_size 4 of 6 players (+ possibly admin/others as candidates)
    date = next_free_date(admin)
    ch = challenge_create(admin, date, [c["id"] for c in ais], [c["id"] for c in reals], jury_size=100)
    cid = ch["id"]
    C.ok(ch["status"] == "draft" and set(ch["ai_option_ids"]) == {c["id"] for c in ais}, "challenge create detail", ch.get("status"))
    C.ok(p0.get(f"/api/challenges/{cid}/options/").status_code in (400, 404), "draft hidden from players")
    r = admin.post(f"/api/backoffice/challenges/{cid}/update/", {"title": "QA renamed"})
    C.ok(r.status_code == 200 and r.json()["title"] == "QA renamed", "draft update partial")
    r = admin.post(f"/api/backoffice/challenges/{cid}/open/")
    C.ok(r.status_code == 200 and r.json()["status"] == "selection", "open -> selection", r.text[:120])
    C.ok(admin.post(f"/api/backoffice/challenges/{cid}/update/", {"title": "again"}).status_code == 400, "update after open refused")
    C.ok(p0.post(f"/api/backoffice/challenges/{cid}/close/").status_code == 403, "player on backoffice -> 403")
    C.ok(ch["selection_starts_at"].endswith(("+01:00", "+02:00")), "datetimes carry the Europe/Zagreb offset", ch["selection_starts_at"])

    # admins don't play
    r = admin.post(f"/api/challenges/{cid}/submit/", {"content_id": ais[0]["id"]})
    C.ok(r.status_code == 403 and r.json()["message"] == "Administratori ne sudjeluju u igri.", "submit as admin -> 403", r.text[:120])
    td = admin.get("/api/game/today/").json()
    C.ok(td["step"] == {"key": "admin", "deadline": None}, "admin step", td["step"])
    C.ok(admin.get(f"/api/challenges/{cid}/jury/").status_code == 403, "jury as admin -> 403")
    up = admin.get("/api/backoffice/dashboard/").json()["upcoming"]
    C.ok(len(up) == 7 and {"date", "challenge_id", "title", "status"} <= set(up[0]), "dashboard upcoming has 7 days", up[:1])
    C.ok(admin.get("/api/backoffice/contents/?unused=true").status_code == 200, "contents unused filter")

    # selection phase
    picks_content: dict[str, int] = {}
    for e, s in players.items():
        t = s.get("/api/game/today/")
        td = t.json()
        C.ok(t.status_code == 200 and td["challenge"]["id"] == cid and td["challenge"]["status"] == "selection", "today = new round", td.get("challenge"))
        C.ok(not leaks(td, "origin"), "today has no origin")
        C.ok(td["step"]["key"] == "select" and td["step"]["deadline"] == td["challenge"]["selection_ends_at"], "step select", td["step"])
        C.ok(td["challenge"]["selection_starts_at"] and "next_challenge" in td, "today has selection_starts_at + next_challenge")
        s.post("/api/analytics/events/", {"event": "app_open"})
        s.post("/api/analytics/events/", {"event": "challenge_view", "challenge_id": cid})
        o = s.get(f"/api/challenges/{cid}/options/")
        opts = o.json()
        C.ok(o.status_code == 200 and len(opts) == 4 and not leaks(opts, "origin", "title"), "options 4, no origin", o.text[:100])
        pick = rng.choice(opts)["id"]
        r = s.post(f"/api/challenges/{cid}/submit/", {"content_id": pick})
        C.ok(r.status_code == 201 and r.json()["content_id"] == pick and not leaks(r.json(), "origin"), "submit", r.text[:100])
        picks_content[e] = pick
        C.ok(s.post(f"/api/challenges/{cid}/submit/", {"content_id": pick}).status_code == 400, "second submit refused")
        td = s.get("/api/game/today/").json()
        C.ok(td["my_submission"]["content_id"] == pick and any(t["key"] == "select" and t["done"] for t in td["tasks"]), "today shows submission done")
        C.ok(td["step"]["key"] == "wait_voting", "step wait_voting after submit", td["step"])
    C.ok(players[emails[1]].post(f"/api/challenges/{cid}/submit/", {"content_id": 999999}).status_code in (400, 404), "invalid content refused")
    C.ok(p0.get(f"/api/challenges/{cid}/jury/").status_code in (400, 403), "jury before voting refused")
    C.ok(p0.get(f"/api/challenges/{cid}/reveal/").status_code in (400, 403, 404), "reveal before close refused")
    dash = admin.get("/api/backoffice/dashboard/").json()
    C.ok(dash["challenge"]["id"] == cid and dash["challenge"]["submissions"] == 6, "dashboard submissions", dash)

    # voting phase
    r = admin.post(f"/api/backoffice/challenges/{cid}/start-voting/")
    C.ok(r.status_code == 200 and r.json()["status"] == "voting", "start-voting", r.text[:120])
    detail = admin.get(f"/api/backoffice/challenges/{cid}/").json()
    item_origin = {it["item_id"]: it["origin"] for it in detail["items"]}
    content_item = {it["content_id"]: it["item_id"] for it in detail["items"]}
    C.ok(len(item_origin) == len(set(picks_content.values())) + 3, "jury items = distinct picks + 3 real", len(item_origin))
    juror_nicks = {j["nickname"] for j in detail["jurors"]}
    late = Sess(f"e2e-{RUN}-late@oneye.local")  # registers after the jury was drawn -> not a juror
    late.login()
    C.ok(late.me["nickname"] not in juror_nicks and all(s.me["nickname"] in juror_nicks for s in players.values()), "jury = all earlier candidates", len(juror_nicks))
    sessions = {**players, admin.email: admin, late.email: late}
    votes: dict[str, dict[int, str]] = {}
    non_juror_checked = False
    for e, s in sessions.items():
        r = s.get(f"/api/challenges/{cid}/jury/")
        is_juror = s.me["nickname"] in juror_nicks
        if not is_juror:
            C.ok(r.status_code == 403, f"non-juror {e} -> 403", r.status_code)
            non_juror_checked = True
            r2 = s.post(f"/api/challenges/{cid}/jury/vote/", {"item_id": next(iter(item_origin)), "decision": "accept"})
            C.ok(r2.status_code == 403, "non-juror vote -> 403", r2.status_code)
            if s is not admin:
                step = s.get("/api/game/today/").json()["step"]
                C.ok(step["key"] == "wait_results", "step wait_results for non-juror / missed selection", step)
            continue
        body = r.json()
        C.ok(r.status_code == 200, f"juror {e} gets jury", r.text[:100])
        C.ok(s.get("/api/game/today/").json()["step"]["key"] == "jury", "step jury before voting")
        C.ok(not leaks(body, "origin", "content_id", "title", "decision"), "jury has no origin/content ids")
        own_item = content_item.get(picks_content.get(e)) if e in picks_content else None
        ids = [i["item_id"] for i in body["items"]]
        C.ok(own_item not in ids, "own pick excluded from jury", e)
        C.ok(body["total"] == len(ids) and body["voted"] == 0, "jury progress 0", body["total"])
        votes[e] = {}
        for it in body["items"]:
            d = rng.choice(["accept", "reject"])
            r = s.post(f"/api/challenges/{cid}/jury/vote/", {"item_id": it["item_id"], "decision": d, "confidence": rng.choice([1, 2, 3, None])})
            C.ok(r.status_code == 201 and not leaks(r.json(), "origin"), "vote", r.text[:100])
            votes[e][it["item_id"]] = d
            C.ok(s.post(f"/api/challenges/{cid}/jury/vote/", {"item_id": it["item_id"], "decision": d}).status_code == 400, "double vote refused")
        if own_item:
            C.ok(s.post(f"/api/challenges/{cid}/jury/vote/", {"item_id": own_item, "decision": "accept"}).status_code in (400, 403, 404), "vote on own pick refused")
        body = s.get(f"/api/challenges/{cid}/jury/").json()
        C.ok(body["voted"] == body["total"] and all(i["my_vote"] for i in body["items"]), "jury complete")
        td = s.get("/api/game/today/").json()
        C.ok(td["is_juror"] and td["jury_progress"]["voted"] == td["jury_progress"]["total"], "today jury progress")
        C.ok(td["step"]["key"] == "wait_results", "step wait_results after all votes", td["step"])
        C.ok(not leaks(td, "origin"), "today (voting) no origin")
        C.ok(s.get(f"/api/challenges/{cid}/reveal/").status_code in (400, 403, 404), "reveal while voting refused")
    C.ok(non_juror_checked, "had a non-juror")
    # report
    jr = next(e for e in votes)
    one_item = next(iter(votes[jr]))
    r = sessions[jr].post(f"/api/challenges/{cid}/jury/report/", {"item_id": one_item, "reason": "Neprimjeren sadržaj"})
    C.ok(r.status_code == 201, "jury report 201", r.text[:100])
    reps = admin.get("/api/backoffice/reports/").json()
    mine = [x for x in reps if x["challenge_id"] == cid]
    C.ok(len(mine) == 1 and mine[0]["status"] == "open" and mine[0]["content_image_url"].startswith("/media/"), "admin reports list", mine[:1])
    r = admin.post(f"/api/backoffice/reports/{mine[0]['id']}/resolve/", {"remove_content": False})
    C.ok(r.status_code == 200 and r.json()["status"] == "resolved", "resolve report", r.text[:100])
    detail = admin.get(f"/api/backoffice/challenges/{cid}/").json()
    C.ok(sum(j["voted"] for j in detail["jurors"]) == sum(len(v) for v in votes.values()), "backoffice votes == cast votes")
    C.ok(all(not leaks(x, "email") for x in [detail]), "no email in challenge detail")

    # before closing: scores baseline
    before = {e: s.get("/api/scores/me/").json() for e, s in sessions.items()}

    # reveal phase
    r = admin.post(f"/api/backoffice/challenges/{cid}/close/")
    C.ok(r.status_code == 200 and r.json()["status"] == "revealed", "close -> revealed", r.text[:120])
    C.ok(admin.post(f"/api/backoffice/challenges/{cid}/close/").status_code == 200, "close idempotent")
    other_running = any(c["status"] in ("selection", "voting") for c in admin.get("/api/backoffice/challenges/").json())
    step = next(iter(players.values())).get("/api/game/today/").json()["step"]
    # a still-running demo round (core_seed) is "newest running" and wins over this revealed round
    C.ok(step == {"key": "results", "deadline": None} or other_running, "step results", step)
    board = next(iter(players.values())).get("/api/scores/leaderboard/").json()
    C.ok(admin.me["nickname"] not in {x["nickname"] for x in board}, "admin not on the leaderboard")
    picks_item = {e: content_item[c] for e, c in picks_content.items()}
    decisions, pts = expected_points(item_origin, votes, picks_item)
    for e, s in sessions.items():
        r = s.get(f"/api/challenges/{cid}/reveal/")
        C.ok(r.status_code == 200, f"reveal {e}", r.text[:100])
        rv = r.json()
        by_id = {i["item_id"]: i for i in rv["items"]}
        C.ok(set(by_id) == set(item_origin), "reveal lists all items")
        for iid, it in by_id.items():
            C.ok(it["origin"] == item_origin[iid], "reveal origin correct")
            exp_c = [sum(1 for v in votes.values() if v.get(iid) == "accept"), sum(1 for v in votes.values() if v.get(iid) == "reject")]
            C.ok([it["accept_count"], it["reject_count"]] == exp_c and it["decision"] == decisions[iid], "decision/counts match votes", (it, exp_c, decisions[iid]))
            C.ok(it["i_submitted"] == (picks_item.get(e) == iid), "i_submitted")
            C.ok(it["my_vote"] == votes.get(e, {}).get(iid), "my_vote", (e, iid, it["my_vote"], votes.get(e, {}).get(iid)))
        exp = pts.get(e, {"player": 0, "juror": 0, "total": 0})
        C.ok(rv["my_points"] == exp, f"points for {e}", (rv["my_points"], exp))
        sc = s.get("/api/scores/me/").json()
        C.ok(sc["total_points"] - before[e]["total_points"] == exp["total"], "scores/me delta", (sc, before[e], exp))
        C.ok(sc["challenges_played"] >= (0 if e in (late.email, admin.email) else 1), "challenges_played")
        s.post("/api/analytics/events/", {"event": "reveal_view", "challenge_id": cid})
    fooled = sum(1 for e in picks_item if decisions[picks_item[e]] == "accepted")
    lb = p0.get("/api/scores/leaderboard/")
    C.ok(lb.status_code == 200, "leaderboard 200", lb.status_code)
    lbj = lb.json()
    me = [x for x in lbj if x["is_me"]]
    C.ok(len(me) == 1 and not leaks(lbj, "email"), "leaderboard has me, no email")
    ranks = [x["rank"] for x in lbj]
    C.ok(ranks == sorted(ranks) and all(
        (lbj[i]["rank"] == lbj[i - 1]["rank"]) == (lbj[i]["points"] == lbj[i - 1]["points"]) for i in range(1, len(lbj))), "leaderboard ordered, ties share rank")
    by_nick = {x["nickname"]: x for x in lbj}
    for e, s in sessions.items():
        row = by_nick.get(s.me["nickname"])
        sc = s.get("/api/scores/me/").json()
        if e in (late.email, admin.email):
            C.ok(row is None and sc["rank"] is None, "non-participant not on leaderboard, rank null")
            continue
        C.ok(row is not None and row["points"] == sc["total_points"], f"leaderboard points == scores/me {e}", (row, sc))
        C.ok(sc["jury_accuracy"] is None or 0 <= sc["jury_accuracy"] <= 1, "jury_accuracy 0..1")
        td = s.get("/api/game/today/").json()
        C.ok(td["rank"] == sc["rank"] and td["total_points"] == sc["total_points"], "today rank/points == scores/me")
        C.ok(td["last_revealed_challenge_id"] == cid and (td["tasks"] == [] or td["challenge"]["id"] != cid), "today after reveal", (td["last_revealed_challenge_id"], cid, td["tasks"]))
        C.ok(any(h["id"] == cid and h["my_points"] == pts.get(e, {"total": 0})["total"] for h in s.get("/api/challenges/history/").json()), "history entry")
    top = p0.get("/api/game/today/").json()["leaderboard_top"]
    C.ok(len(top) <= 5, "leaderboard_top <= 5")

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
    rows = admin.get("/api/backoffice/challenges/").json()
    row = next(x for x in rows if x["id"] == cid)
    C.ok(row["submissions"] == 6 and row["votes"] == sum(len(v) for v in votes.values()) and row["status"] == "revealed", "challenge list row", row)
    users = admin.get("/api/backoffice/users/").json()
    C.ok(len(users) >= 7 and {"id", "nickname", "email", "is_staff", "is_active"} <= set(users[0]), "users list")
    an = admin.get("/api/backoffice/analytics/")
    C.ok(an.status_code == 200, "analytics 200", an.text[:200])
    an = an.json()
    C.ok({"participation_by_day", "detection_accuracy", "juror_agreement", "items", "user_accuracy", "most_fooling"} <= set(an), "analytics keys")
    day = next((d for d in an["participation_by_day"] if d["submissions"] >= 6), None)
    C.ok(day is not None, "analytics participation has the round", an["participation_by_day"][-3:])
    C.ok(not leaks(an["user_accuracy"], "email") and all(len(u["pseudonym"]) == 36 for u in an["user_accuracy"]), "analytics uses pseudonyms")
    total_items = sum(an["items"].values())
    C.ok(total_items >= len(item_origin), "analytics items counts", an["items"])
    for table in ("votes", "submissions", "events", "scores"):
        r = admin.get(f"/api/backoffice/analytics/export/?table={table}")
        C.ok(r.status_code == 200 and "text/csv" in r.headers.get("content-type", "") and "@oneye.local" not in r.text, f"csv {table}", r.status_code)
        if table == "votes":
            C.ok(len(r.text.strip().splitlines()) - 1 >= sum(len(v) for v in votes.values()), "csv votes rows")
    C.ok(admin.get("/api/backoffice/analytics/export/?table=nope").status_code == 400, "csv unknown table 400")
    C.ok(p0.get("/api/backoffice/analytics/").status_code == 403, "analytics for player -> 403")

    # ban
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
    C.ok(admin.post(f"/api/backoffice/users/{next(u['id'] for u in users if u['email']=='admin@oneye.local')}/ban/").status_code == 400, "cannot ban self")

    # logout
    s = players[emails[3]]
    C.ok(s.post("/api/auth/logout/").status_code == 204, "logout 204")
    C.ok(s.get("/api/auth/me/").status_code == 401, "me after logout -> 401")

    # delete account
    d = Sess(f"e2e-{RUN}-del@oneye.local")
    d.login()
    C.ok(d.post("/api/users/me/delete/").status_code == 204, "delete account")
    C.ok(d.get("/api/auth/me/").status_code == 401, "deleted session gone")

    # ---- game_advance by time ----
    adv_ais = [upload_content(admin, "ai", f"e2e-{RUN}-t{i}", rng.randrange(10**6)) for i in range(2)]
    adv_real = [upload_content(admin, "real", f"e2e-{RUN}-tr", rng.randrange(10**6))]
    adv = challenge_create(admin, next_free_date(admin), [c["id"] for c in adv_ais], [c["id"] for c in adv_real], 2, sel_in=8, vote_in=20)
    aid = adv["id"]
    C.ok(admin.post(f"/api/backoffice/challenges/{aid}/open/").status_code == 200, "advance round open")
    pl = players[emails[0]]
    pl.post(f"/api/challenges/{aid}/submit/", {"content_id": adv_ais[0]["id"]})
    def status() -> str:
        return admin.get(f"/api/backoffice/challenges/{aid}/").json()["status"]
    def run_advance() -> None:
        subprocess.run(["docker", "compose", "exec", "-T", "backend", "uv", "run", "manage.py", "game_advance"],
                       cwd=ROOT, capture_output=True, text=True)
    time.sleep(1)
    run_advance()
    C.ok(status() == "selection", "game_advance before ends_at changes nothing", status())
    time.sleep(9)
    run_advance()
    C.ok(status() in ("voting", "revealed"), "game_advance selection -> voting after ends_at", status())
    time.sleep(max(0, 21 - 10))
    run_advance()
    C.ok(wait_until(lambda: status() == "revealed", 10), "game_advance voting -> revealed", status())
    C.ok(pl.get(f"/api/challenges/{aid}/reveal/").status_code == 200, "advanced round reveal readable")

    # error log sanity: no 5xx seen by any session
    five = [(s.email, c) for s in [anon, admin, *players.values()] for c in s.statuses if c >= 500]
    C.ok(not five, "no 5xx responses", five[:5])
    return C.summary()


if __name__ == "__main__":
    sys.exit(main())
