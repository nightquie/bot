import json, urllib.request, os, re
from datetime import datetime, timedelta
from patchright.sync_api import sync_playwright
from pypasser.captcha import recaptcha, turnstile
import ddddocr

user = os.environ["GH_USER"]
repo = os.environ["GH_REPO"]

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

def solve(page):
    if page.locator(".g-recaptcha").count():
        try:
            recaptcha.v2.solve(page)
        except Exception:
            from twocaptcha import TwoCaptcha
            sk = page.locator(".g-recaptcha").get_attribute("data-sitekey")
            token = TwoCaptcha("5b935b0eff67329898b2d71036240994").recaptcha(
                sitekey=sk, url=page.url)["code"]
            page.evaluate(f"""
              document.querySelector(
                'textarea[name="g-recaptcha-response"]').value = "{token}"
            """)
    elif page.locator(".cf-turnstile").count():
        turnstile.solve(page)

    iframes = page.locator("iframe")
    for i in range(iframes.count()):
        try:
            frame = iframes.nth(i).content_frame
            if not frame: continue
            img = frame.locator("img")
            if img.count() == 0: continue
            if frame.locator("[id='1']").count() == 0: continue
            img_bytes = img.first.screenshot()
            ocr = ddddocr.DdddOcr(show_ad=False)
            text = ocr.classification(img_bytes)
            digits = re.sub(r'[^0-9]', '', text)
            print(f"CAPTCHA OCR: {digits}")
            for d in digits:
                frame.locator(f"[id='{d}']").click()
            frame.get_by_role("button", name="Ověřit").click()
            page.wait_for_timeout(2000)
            break
        except Exception:
            continue

def safe_action(page, act):
    try:
        eval(act)
    except Exception as e:
        print(f"Action failed: {e}")
        m = re.search(r"get_by_role\('button',\s*name='([^']+)'\)\.click\(\)", act)
        if m:
            page.evaluate(f"""
                [...document.querySelectorAll('button')].find(
                    b => b.textContent.trim().includes('{m.group(1)}')
                )?.click()
            """)
        else:
            raise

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
            safe_action(page, act)
        page.wait_for_timeout(2000)
    page.close()   
