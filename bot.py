import json, urllib.request, os, re, random, time
from datetime import datetime, timedelta
from patchright.sync_api import sync_playwright
from pypasser.captcha import recaptcha, turnstile
import ddddocr

def rand_wait():
    """Random prodleva 30s – 2min."""
    s = random.randint(30, 120)
    print(f"Wait: {s}s")
    time.sleep(s)

user = os.environ["GH_USER"]
repo = os.environ["GH_REPO"]

# MEZERA 2,5h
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
            token = TwoCaptcha("NOVY_API_KEY").recaptcha(
                sitekey=sk, url=page.url)["code"]
            page.evaluate(f"""
              document.querySelector(
                'textarea[name="g-recaptcha-response"]').value = "{token}"
            """)
    elif page.locator(".cf-turnstile").count():
        turnstile.solve(page)

    # Image CAPTCHA (číslice)
    iframes = page.locator("iframe")
    for i in range(iframes.count()):
        try:
            frame = iframes.nth(i).content_frame
            if not frame:
                continue
            img = frame.locator("img")
            if img.count() == 0:
                continue
            if frame.locator("[id='1']").count() == 0:
                continue
            img_bytes = img.first.screenshot()
            ocr = ddddocr.DdddOcr(show_ad=False)
            text = ocr.classification(img_bytes)
            digits = re.sub(r'[^0-9]', '', text)
            print(f"CAPTCHA OCR: {digits}")
            for d in digits:
                frame.locator(f"[id='{d}']").click()
                time.sleep(random.uniform(0.5, 1.5))
            frame.get_by_role("button", name="Ověřit").click()
            page.wait_for_timeout(2000)
            break
        except Exception:
            continue

cfg_url = f"https://raw.githubusercontent.com/{user}/{repo}/main/config.json"
cfg = json.loads(urllib.request.urlopen(cfg_url).read())

with sync_playwright() as pw:
    page = pw.chromium.launch(
        headless=False,
        args=["--no-sandbox", "--disable-gpu"]
    ).new_page()

    # Random user agent (lidský)
    page.set_extra_http_headers({
        "User-Agent": random.choice([
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        ])
    })

    for i, site in enumerate(cfg["sites"]):
        if i > 0:
            rand_wait()  # prodleva MEZI weby
        page.goto(site["url"], timeout=45000)
        page.wait_for_timeout(random.randint(3000, 7000))  # načtení stránky
        solve(page)
        for act in site["actions"]:
            time.sleep(random.uniform(1, 3))  # prodleva mezi akcemi
            eval(act)
        page.wait_for_timeout(random.randint(2000, 5000))

    page.close()   
