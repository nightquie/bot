import json, urllib.request, os
from datetime import datetime, timedelta
from patchright.sync_api import sync_playwright
from pypasser.captcha import recaptcha, turnstile
import ddddocr

user = os.environ["GH_USER"]
repo = os.environ["GH_REPO"]

# MEZERA 2,5h (přeskočí při chybě)
try:
    url = f"https://api.github.com/repos/{user}/{repo}/actions/runs?status=success&per_page=1"
    data = json.loads(urllib.request.urlopen(url).read())
    runs = data.get("workflow_runs", [])
    if runs:
        last = datetime.fromisoformat(runs[0]["updated_at"].replace("Z",""))
        if datetime.utcnow() - last < timedelta(hours=2.5):
            print("Mezera < 2,5h – skip"); exit()
except Exception as e:
    print(f"Gap check skipped: {e}")   
if runs:
    last = datetime.fromisoformat(runs[0]["updated_at"].replace("Z",""))
    if datetime.utcnow() - last < timedelta(hours=2.5):
        print("Mezera < 2,5h – skip"); exit()

def solve(page):
    if page.locator(".g-recaptcha").count():
        try:
            recaptcha.v2.solve(page)
        except Exception:
            from twocaptcha import TwoCaptcha
            sk = page.locator(".g-recaptcha").get_attribute("data-sitekey")
            token = TwoCaptcha("TVUJ_API_KEY").recaptcha(
                sitekey=sk, url=page.url)["code"]
            page.evaluate(f"""
              document.querySelector(
                'textarea[name="g-recaptcha-response"]').value = "{token}"
            """)
    elif page.locator(".cf-turnstile").count():
        turnstile.solve(page)   

cfg_url = f"https://raw.githubusercontent.com/{user}/{repo}/main/config.json"
cfg = json.loads(urllib.request.urlopen(cfg_url).read())

with sync_playwright() as pw:
    page = pw.chromium.launch(
        headless=False,
        args=["--no-sandbox", "--disable-gpu"]
    ).new_page()
    for site in cfg["sites"]:
        page.goto(site["url"], timeout=45000)
        solve(page)
        for act in site["actions"]:
            eval(act)
    page.close()   
