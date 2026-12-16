"""Headless Chrome click-through at 390x844 (phone): three new players play today's round (judge 8, pick, own result).

    BASE_URL=<url of the test stack> SHOT_DIR=/tmp/shots uv run --with playwright python scripts/browser_smoke.py

Needs an open round today (the scheduler makes one when there are images; `core_seed` also does). Player 1 does the
detailed run (swipes, reloads in the middle of judging and before the pick, home page in every step, /porota redirect);
players 2 and 3 run it straight through. Checks horizontal overflow on every page and collects console/page errors.
Screenshots go to SHOT_DIR (look at them for layout and Croatian wording). Also loads the main admin pages.
"""
import os, sys, uuid
from playwright.sync_api import sync_playwright
B = os.environ.get("BASE_URL", "").strip().rstrip("/")
if not B:
    sys.exit("BASE_URL is not set. Set it explicitly (no default), so the script never hits the wrong stack.")
D = os.environ.get("SHOT_DIR", "/tmp/oneye-shots") + "/"
os.makedirs(D, exist_ok=True)
RUN = uuid.uuid4().hex[:6]
problems=[]; errs=[]
OVER="""() => { const w = document.documentElement.clientWidth; const bad = [];
  document.querySelectorAll('body *').forEach(e => { const r = e.getBoundingClientRect();
    if (r.width > 0 && (r.right > w + 1 || r.left < -1) && getComputedStyle(e).position !== 'fixed' && !e.closest('[class*=overflow-x-auto]')) bad.push(e.tagName + '.' + String(e.className).slice(0, 40) + ' ' + Math.round(r.right)); });
  return {w, scroll: document.documentElement.scrollWidth, bad: bad.slice(0, 5)}; }"""
def over(page,label):
    page.wait_for_load_state("networkidle"); w=page.evaluate(OVER)
    ok=w["scroll"]<=w["w"] and not w["bad"]; print(("ok   " if ok else "FAIL ")+"overflow "+label, "" if ok else w)
    if not ok: problems.append("overflow "+label)
def shot(page,name): page.screenshot(path=D+name+".png")
def txt(page): return page.inner_text("body").replace("\n"," | ")
def home(page,name,expect):
    page.goto(B+"/pocetna"); page.wait_for_load_state("networkidle"); page.wait_for_timeout(400)
    t=txt(page); shot(page,name); over(page,name); print(" ",name,"->",t[:330])
    if expect and expect not in t: problems.append(f"{name}: expected {expect!r}")
def login(page,email):
    page.goto(B+"/login"); page.fill("#email",email); page.click("button[type=submit]")
    page.wait_for_url(lambda u: "/login" not in u)
    if "privola" in page.url:
        page.check("input[type=checkbox]"); page.get_by_role("button",name="Prihvaćam").click(); page.wait_for_url("**/pocetna")
def cur(page): return page.locator("[data-testid=swipe-card] img").first.get_attribute("src")
def wait_new(page,old): page.wait_for_function("old => document.querySelector('[data-testid=swipe-card] img')?.getAttribute('src') !== old", arg=old, timeout=8000)
def btn(page,which,old=None):
    src=cur(page); page.get_by_role("button",name="Propusti u feed" if which=="accept" else "Zaustavi objavu").click()
    return src
def swipe(page,cdp,dx):
    card=page.locator("[data-testid=swipe-card]"); b=card.bounding_box(); x0,y=b["x"]+b["width"]/2,b["y"]+b["height"]/2
    cdp.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":x0,"y":y}]})
    for k in range(1,9):
        cdp.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":x0+dx*k/8,"y":y}]}); page.wait_for_timeout(16)
    cdp.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
def judge_one(page,mode,cdp=None):
    old=cur(page)
    if mode=="swipe": swipe(page,cdp,220)
    elif mode=="swipel": swipe(page,cdp,-220)
    else: btn(page,mode)
    try: wait_new(page,old)
    except Exception: page.wait_for_timeout(1500)
def run(pw,name,email,detail):
    br=pw.chromium.launch(executable_path="/usr/bin/google-chrome",headless=True)
    ctx=br.new_context(viewport={"width":390,"height":844},device_scale_factor=2,has_touch=True,is_mobile=True)
    page=ctx.new_page()
    page.on("console",lambda m: errs.append((name,m.type,m.text)) if m.type=="error" else None); page.on("pageerror",lambda e: errs.append((name,"pageerror",str(e))))
    login(page,email)
    p=name+"_"
    home(page,p+"home_vote","Ocijeni")
    page.goto(B+"/porota"); page.wait_for_url("**/izazov"); print("  /porota ->",page.url)
    page.wait_for_selector("[data-testid=swipe-card]"); over(page,p+"izazov_first")
    if detail: shot(page,p+"judging_first")
    if page.get_by_role("button",name="Razumijem").count(): page.get_by_role("button",name="Razumijem").click()
    modes=["accept","reject","swipe","swipel","accept","reject","accept","reject"] if detail else ["accept","reject"]*4
    for i,m in enumerate(modes):
        judge_one(page,m,page.context.new_cdp_session(page) if "swipe" in m else None)
        if i==2:
            if detail:
                shot(page,p+"judging_mid"); txt_=txt(page); print("  progress text:",txt_[:150])
                page.reload(); page.wait_for_selector("[data-testid=swipe-card]"); print("  after reload:",txt(page)[:150]); over(page,p+"after_reload_judging")
                home(page,p+"home_mid_judging","3"); page.goto(B+"/izazov"); page.wait_for_selector("[data-testid=swipe-card]")
        if i==6 and detail: shot(page,p+"judging_last")
    page.wait_for_selector("text=Odaberi AI sliku",timeout=15000); shot(page,p+"pick"); over(page,p+"pick"); print("  pick:",txt(page)[:250])
    if detail:
        page.reload(); page.wait_for_selector("text=Odaberi AI sliku"); print("  reload at pick ok")
        home(page,p+"home_pick","Odaberi"); page.goto(B+"/izazov"); page.wait_for_selector("text=Odaberi AI sliku")
    page.get_by_label("Odaberi sliku 2").click(); shot(page,p+"pick_chosen") if detail else None
    page.get_by_role("button",name="Potvrdi odabir").click(); shot(page,p+"pick_confirm") if detail else None
    page.get_by_role("dialog").get_by_role("button",name="Potvrdi",exact=True).click()
    page.wait_for_selector("text=Rezultat",timeout=10000); page.wait_for_timeout(1000); shot(page,p+"result"); over(page,p+"result"); print("  result:",txt(page)[:700])
    if detail:
        page.reload(); page.wait_for_load_state("networkidle"); print("  reload at result:",txt(page)[:120])
    home(page,p+"home_done","")
    br.close()
def admin_pages(pw):
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
    page = br.new_context(viewport={"width": 390, "height": 844}).new_page()
    login(page, "admin@oneye.local")
    page.wait_for_url("**/admin**")
    for r in ["/admin", "/admin/sadrzaj", "/admin/izazovi", "/admin/korisnici", "/admin/analitika"]:
        page.goto(B + r)
        over(page, "admin " + r)
    shot(page, "admin_analytics")
    br.close()


with sync_playwright() as pw:
    run(pw,"p1",f"smoke-{RUN}-1@oneye.local",True)
    run(pw,"p2",f"smoke-{RUN}-2@oneye.local",False)
    run(pw,"p3",f"smoke-{RUN}-3@oneye.local",False)
    admin_pages(pw)
# the anonymous /api/auth/me/ call on the login page is a deliberate 401
real_errs = [e for e in errs if "401" not in e[2]]
print("console/page errors:", real_errs)
if real_errs:
    problems.append("console or page errors")
print("PROBLEMS:", problems)
sys.exit(1 if problems else 0)
