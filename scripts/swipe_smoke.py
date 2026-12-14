"""Swipe-voting smoke test (390x844, touch emulation) for the jury screen.

    uv run --with playwright --with requests --with pillow python scripts/swipe_smoke.py

Needs a seeded round in `selection`. Players igrac1..3 pick, admin starts voting, igrac1 (juror) swipes:
right drag, left drag, short drag (springs back, no vote), then a button vote. Votes are verified through api.jury.
Afterwards: `docker compose exec backend uv run manage.py core_seed --reset-round`.
"""
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import BASE, Checks, Sess  # noqa: E402

C = Checks()

# ---- API setup
admin = Sess("admin@oneye.local")
admin.login()
players = [Sess(f"igrac{i}@oneye.local") for i in (1, 2, 3)]
cid = None
for i, s in enumerate(players):
    s.login()
    td = s.get("/api/game/today/").json()
    cid = td["challenge"]["id"]
    opts = s.get(f"/api/challenges/{cid}/options/").json()
    r = s.post(f"/api/challenges/{cid}/submit/", {"content_id": opts[i]["id"]})
    C.ok(r.status_code == 201, f"igrac{i+1} submit", r.text[:100])
r = admin.post(f"/api/backoffice/challenges/{cid}/start-voting/")
C.ok(r.status_code == 200, "start-voting", r.text[:100])
juror = players[0]


def votes() -> dict[int, str]:
    body = juror.get(f"/api/challenges/{cid}/jury/").json()
    return {i["item_id"]: i["my_vote"] for i in body["items"] if i["my_vote"]}


def current_src(page) -> str:
    return page.locator("[data-testid=swipe-card] img").first.get_attribute("src")


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, is_mobile=True)
    page = ctx.new_page()
    page.goto(BASE + "/login")
    page.fill("#email", "igrac1@oneye.local")
    page.click("button[type=submit]")
    page.wait_for_url("**/pocetna")
    page.goto(BASE + "/porota")
    card = page.locator("[data-testid=swipe-card]")
    card.wait_for()
    C.ok(page.get_by_text("Povuci desno za Propusti u feed").is_visible(), "first-time hint shown")
    page.get_by_role("button", name="Razumijem").click()
    C.ok(not page.get_by_text("Povuci desno za Propusti u feed").is_visible(), "hint dismissed")
    cdp = ctx.new_cdp_session(page)

    def touch_drag(dx: float, steps: int = 8, step_ms: int = 16) -> None:
        b = card.bounding_box()
        x0, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x0, "y": y}]})
        for k in range(1, steps + 1):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x0 + dx * k / steps, "y": y}]})
            page.wait_for_timeout(step_ms)
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    def overflow_ok() -> bool:
        return page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")

    def wait_new(old: str) -> None:
        page.wait_for_function("old => document.querySelector('[data-testid=swipe-card] img')?.getAttribute('src') !== old", arg=old, timeout=5000)

    # 1. right drag => accept
    src1 = current_src(page)
    b = card.bounding_box()
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": b["x"] + 100, "y": b["y"] + 150}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": b["x"] + 200, "y": b["y"] + 150}]})
    page.wait_for_timeout(50)
    C.ok(overflow_ok(), "no horizontal overflow mid-drag")
    C.ok(card.get_by_text("PROPUSTI").evaluate("e => +getComputedStyle(e).opacity") > 0.3, "PROPUSTI stamp visible mid-drag")
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    wait_new(src1)
    v = votes()
    C.ok(list(v.values()) == ["accept"], "right drag recorded accept", v)

    # 2. left drag => reject
    src2 = current_src(page)
    touch_drag(-200)
    wait_new(src2)
    v = votes()
    C.ok(sorted(v.values()) == ["accept", "reject"], "left drag recorded reject", v)

    # 3. short drag springs back, no vote
    src3 = current_src(page)
    touch_drag(40, steps=12, step_ms=40)
    page.wait_for_timeout(600)
    C.ok(len(votes()) == 2 and current_src(page) == src3, "short drag: no vote, same card")
    tr = card.evaluate("e => getComputedStyle(e).transform")
    C.ok(tr in ("none", "matrix(1, 0, 0, 1, 0, 0)"), "card sprung back", tr)

    # 4. button vote (+ keyboard-free)
    page.get_by_role("button", name="Vrlo siguran/na").click()
    page.get_by_role("button", name="Propusti u feed").click()
    wait_new(src3)
    v = votes()
    C.ok(sorted(v.values()) == ["accept", "accept", "reject"], "button vote recorded accept", v)
    C.ok("Glas zabilježen: propušteno" in page.inner_text("body"), "aria-live announcement")
    browser.close()

sys.exit(C.summary())
