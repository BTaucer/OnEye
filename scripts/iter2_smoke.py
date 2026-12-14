"""Iteration 2 browser check at 390x844 (system Chrome). Run on a freshly seeded DB (core_seed):

    uv run --with playwright --with requests --with pillow python scripts/iter2_smoke.py player      # step card flow + staff + admin form
    uv run --with playwright --with requests --with pillow python scripts/load.py                    # data for the charts
    uv run --with playwright --with requests --with pillow python scripts/iter2_smoke.py analytics   # analytics page + overflow

Screenshots go to $SHOTS (default /tmp/claude-1000/s/997629496643/scratchpad). Re-seed afterwards (`core_seed --reset-round`).
"""
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(__file__))
from playwright.sync_api import sync_playwright  # noqa: E402

from common import BASE, Sess  # noqa: E402

SHOTS = os.environ.get("SHOTS", "/tmp/claude-1000/s/997629496643/scratchpad")
problems: list[str] = []


def check(cond: bool, label: str, detail: object = "") -> None:
    print(("ok   " if cond else "FAIL ") + label, "" if cond else detail)
    if not cond:
        problems.append(label)


def overflow(page, label: str) -> None:
    page.wait_for_load_state("networkidle")
    wide = page.evaluate("""() => { const w = document.documentElement.clientWidth; const bad = [];
      document.querySelectorAll('body *').forEach(e => { const r = e.getBoundingClientRect();
        if (r.width > 0 && (r.right > w + 1 || r.left < -1) && getComputedStyle(e).position !== 'fixed' && !e.closest('[class*=overflow-x-auto]')) bad.push(e.tagName + '.' + String(e.className).slice(0, 40) + ' ' + Math.round(r.right)); });
      return {w, scroll: document.documentElement.scrollWidth, bad: bad.slice(0, 5)}; }""")
    check(wide["scroll"] <= wide["w"] and not wide["bad"], "no overflow " + label, wide)


def login(page, email: str, landing: str) -> None:
    page.goto(BASE + "/login")
    page.fill("#email", email)
    page.click("button[type=submit]")
    page.wait_for_url("**" + landing)
    page.wait_for_load_state("networkidle")


def card(page) -> str:
    page.wait_for_selector("text=Tvoj sljedeći korak")
    page.wait_for_load_state("networkidle")
    return page.locator("section[aria-labelledby=next-h]").inner_text()


def dot(page) -> bool:
    return page.locator("nav[aria-label='Glavna navigacija'] .sr-only").count() > 0


def shot(page, name: str) -> None:
    page.screenshot(path=f"{SHOTS}/iter2_{name}.png", full_page=True)
    print("shot", f"{SHOTS}/iter2_{name}.png")


def home(page, key: str, title: str, button: str | None, want_dot: bool, extra: str = "") -> None:
    page.goto(BASE + "/pocetna")
    txt = card(page)
    check(title in txt, f"{key}: title '{title}'", txt[:200])
    if extra:
        check(extra in txt, f"{key}: text '{extra}'", txt)
    btn = page.locator("section[aria-labelledby=next-h] a")
    if button:
        check(btn.count() == 1 and button in btn.first.inner_text(), f"{key}: button '{button}'", btn.count())
    else:
        check(btn.count() == 0, f"{key}: no button", btn.count())
    check(dot(page) == want_dot, f"{key}: nav dot {want_dot}")
    overflow(page, f"home {key}")
    shot(page, f"home_{key}")


def player() -> None:
    admin = Sess("admin@oneye.local")
    admin.login()
    cs = admin.get("/api/backoffice/challenges/").json()
    cid = next(c["id"] for c in cs if c["status"] == "selection")
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
        ctx = lambda: browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        pg = ctx().new_page()
        login(pg, "igrac1@oneye.local", "/pocetna")
        home(pg, "select", "Odaberi sliku", "Odaberi sliku", True, "do 20:59")
        pg.goto(BASE + "/izazov")
        pg.get_by_label("Odaberi sliku 1").click()
        pg.get_by_role("button", name="Potvrdi odabir").click()
        pg.get_by_role("dialog").get_by_role("button", name="Potvrdi", exact=True).click()
        pg.wait_for_timeout(1000)
        home(pg, "wait_voting", "Čekaš porotu", None, False, "Porota počinje glasati u 20:59")
        s2 = Sess("igrac2@oneye.local")
        s2.login()
        opts = s2.get(f"/api/challenges/{cid}/options/").json()
        check(s2.post(f"/api/challenges/{cid}/submit/", {"content_id": opts[1]["id"]}).status_code in (200, 201), "igrac2 submit")
        r = admin.post(f"/api/backoffice/challenges/{cid}/start-voting/")
        check(r.status_code == 200, "start voting", r.text[:100])
        home(pg, "jury", "Glasaj u poroti", "Idi u porotu", True, "Glasanje traje do")
        p3 = ctx().new_page()
        login(p3, "igrac3@oneye.local", "/pocetna")
        home(p3, "wait_results", "Čekaš rezultate", None, False, "nisi izvučen")
        r = admin.post(f"/api/backoffice/challenges/{cid}/close/")
        check(r.status_code == 200, "close", r.text[:100])
        for name, page in (("igrac1", pg), ("igrac3", p3)):
            home(page, "results_" + name, "Rezultati su tu", "Pogledaj rezultate", False)
            href = page.locator("section[aria-labelledby=next-h] a").first.get_attribute("href")
            check(href == f"/otkrivanje/{cid}", "results link", href)
        pg.goto(BASE + "/poredak")
        overflow(pg, "poredak")
        pg.goto(BASE + f"/otkrivanje/{cid}")
        overflow(pg, "otkrivanje")

        # staff
        ap = ctx().new_page()
        login(ap, "admin@oneye.local", "/admin")
        check(ap.url.rstrip("/").endswith("/admin"), "staff lands on /admin", ap.url)
        ap.goto(BASE + "/pocetna")
        ap.wait_for_url("**/admin")
        check(ap.url.rstrip("/").endswith("/admin"), "staff /pocetna -> /admin", ap.url)
        for path in ("/poredak", "/izazov", "/porota"):
            ap.goto(BASE + path)
            ap.wait_for_timeout(800)
            check("/admin" in ap.url, f"staff {path} redirected", ap.url)
        ap.goto(BASE + "/admin")
        nav = ap.locator("nav[aria-label='Glavna navigacija']").inner_text()
        check(all(w in nav for w in ["Pregled", "Sadržaj", "Izazovi", "Korisnici", "Analitika", "Profil"]) and "Početna" not in nav and "Poredak" not in nav, "staff bottom nav", nav)
        ap.wait_for_load_state("networkidle")
        check(ap.locator("h2:has-text('Sljedećih 7 dana')").count() == 1, "dashboard 7 days")
        check(ap.locator("text=Nije pripremljeno").count() >= 1 and ap.locator("text=Pripremi izazov").count() >= 1, "dashboard unprepared flagged")
        overflow(ap, "admin /admin")
        shot(ap, "admin_dashboard")

        ap.goto(BASE + "/admin/izazovi")
        ap.wait_for_load_state("networkidle")
        overflow(ap, "admin /admin/izazovi")
        ap.get_by_role("button", name="Novi izazov").click()
        ap.wait_for_selector("#c-start")
        d1 = (date.today() + timedelta(days=5)).isoformat()
        d2 = (date.today() + timedelta(days=6)).isoformat()
        ap.fill("#c-date", d1)
        vals = lambda: [ap.input_value(i) for i in ("#c-start", "#c-sel", "#c-vote")]
        check(vals() == [f"{d1}T08:00", f"{d1}T16:00", f"{d1}T21:00"], "times prefilled 08/16/21", vals())
        ap.fill("#c-date", d2)
        check(vals() == [f"{d2}T08:00", f"{d2}T16:00", f"{d2}T21:00"], "times follow date", vals())
        check(ap.locator("label:has-text('(HR vrijeme)')").count() == 3, "3x (HR vrijeme)")
        overflow(ap, "admin create form")
        shot(ap, "admin_form")
        ap.get_by_role("button", name="Odustani").click()
        # copy for next day from the seeded draft (the second-to-last row = draft)
        rows = ap.locator("tbody tr")
        ap.wait_for_selector("tbody tr")
        n = rows.count()
        drow = next(rows.nth(i) for i in range(n) if "Nacrt" in rows.nth(i).inner_text() or "Zakazano" in rows.nth(i).inner_text())
        drow.get_by_role("button", name="Detalji").click()
        ap.wait_for_selector("text=Kopiraj za sljedeći dan")
        check(ap.locator("text=Zakazano").count() >= 1, "scheduled status text shown")
        shot(ap, "admin_challenge_detail")
        ap.get_by_role("button", name="Kopiraj za sljedeći dan").click()
        ap.wait_for_selector("#c-start")
        v = vals()
        check(v[0].endswith("T08:00") and v[1].endswith("T16:00") and v[2].endswith("T21:00") and ap.input_value("#c-date") > "2026-12-15", "copy next day prefilled", (v, ap.input_value("#c-date")))
        overflow(ap, "admin copy form")
        ap.get_by_role("button", name="Odustani").click()

        ap.goto(BASE + "/admin/sadrzaj")
        ap.wait_for_load_state("networkidle")
        before = ap.locator("main img").count()
        ap.get_by_role("button", name="Neiskorištene").click()
        ap.wait_for_load_state("networkidle")
        ap.wait_for_timeout(500)
        after = ap.locator("main img").count()
        check(ap.get_by_role("button", name="Neiskorištene").get_attribute("aria-pressed") == "true", "unused filter on")
        print("content images before/after unused filter:", before, after)
        overflow(ap, "admin sadrzaj unused")
        for path in ("/admin/korisnici", "/profil"):
            ap.goto(BASE + path)
            overflow(ap, "admin " + path)
        browser.close()


def analytics() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
        ap = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2).new_page()
        login(ap, "admin@oneye.local", "/admin")
        ap.goto(BASE + "/admin/analitika")
        ap.wait_for_load_state("networkidle")
        ap.wait_for_selector("text=Učenje kroz dane")
        body = ap.inner_text("main")
        for t in ("Učenje kroz dane", "Točnost po slici", "Točnost porote"):
            check(t in body, "analytics has " + t)
        check(ap.locator("main img").count() >= 2, "content accuracy images", ap.locator("main img").count())
        overflow(ap, "analytics")
        shot(ap, "analytics")
        pl = browser.new_context(viewport={"width": 390, "height": 844}).new_page()
        login(pl, "igrac1@oneye.local", "/pocetna")
        for path in ("/pocetna", "/poredak", "/profil", "/pravila"):
            pl.goto(BASE + path)
            overflow(pl, "player " + path)
        browser.close()


{"player": player, "analytics": analytics}[sys.argv[1]]()
print("PROBLEMS:", problems)
sys.exit(1 if problems else 0)
