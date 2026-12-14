"""Headless Chrome click-through at 390x844 (phone): login, pick an image, plus a horizontal-overflow check on routes.

    uv run --with playwright python scripts/browser_smoke.py   # uses system Chrome (/usr/bin/google-chrome)

Consumes the seeded round (igrac1..3 pick); re-seed with `core_seed --reset-round` afterwards.
"""
import sys

from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"
problems: list[str] = []


def overflow(page, label: str) -> None:
    page.wait_for_load_state("networkidle")
    wide = page.evaluate("""() => { const w = document.documentElement.clientWidth; const bad = [];
      document.querySelectorAll('body *').forEach(e => { const r = e.getBoundingClientRect();
        if (r.width > 0 && (r.right > w + 1 || r.left < -1) && getComputedStyle(e).position !== 'fixed' && !e.closest('[class*=overflow-x-auto]')) bad.push(e.tagName + '.' + String(e.className).slice(0, 40) + ' ' + Math.round(r.right)); });
      return {w, scroll: document.documentElement.scrollWidth, bad: bad.slice(0, 5)}; }""")
    ok = wide["scroll"] <= wide["w"] and not wide["bad"]
    print(("ok   " if ok else "FAIL ") + label, "" if ok else wide)
    if not ok:
        problems.append(label)


def login(page, email: str) -> None:
    page.goto(BASE + "/login")
    page.fill("#email", email)
    page.click("button[type=submit]")
    page.wait_for_url("**/pocetna")


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
    ctx = lambda: browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    page = ctx().new_page()
    for r in ["/", "/login", "/pravila", "/o-eksperimentu"]:
        page.goto(BASE + r)
        overflow(page, "guest " + r)
    ap = ctx().new_page()
    login(ap, "admin@oneye.local")
    for r in ["/pocetna", "/poredak", "/profil", "/admin", "/admin/sadrzaj", "/admin/izazovi", "/admin/korisnici", "/admin/analitika"]:
        ap.goto(BASE + r)
        overflow(ap, "admin " + r)
    pg = ctx().new_page()
    login(pg, "igrac1@oneye.local")
    overflow(pg, "igrac1 /pocetna")
    pg.goto(BASE + "/izazov")
    overflow(pg, "igrac1 /izazov")
    pg.screenshot(path="/tmp/claude-1000/s/997629496643/scratchpad/izazov.png")
    pg.get_by_label("Odaberi sliku 1").click()
    pg.get_by_role("button", name="Potvrdi odabir").click()
    pg.get_by_role("dialog").get_by_role("button", name="Potvrdi", exact=True).click()
    pg.wait_for_timeout(1000)
    overflow(pg, "igrac1 after submit")
    print("after submit text:", pg.inner_text("body")[:120].replace("\n", " | "))
    browser.close()
print("PROBLEMS:", problems)
sys.exit(1 if problems else 0)
