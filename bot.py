import json, urllib.request, os, re, random, time
from datetime import datetime, timedelta
from patchright.sync_api import sync_playwright
from pypasser.captcha import recaptcha, turnstile
import ddddocr

def human_wait(base_min=120, base_max=600):
    """Zakladni prodleva + mezirka (pausa uprostred)."""
    total = random.gauss((base_min + base_max) / 2, (base_max - base_min) / 4)
    total = max(base_min, min(base_max, total))
    # mezirka: 30-50% prodlevy je "aktivni", zbytek je pauza
    active = total * random.uniform(0.3, 0.5)
    pause = total - active
    time.sleep(active)
    # mezirka (simulace scrollu / cteni)
    time.sleep(random.uniform(2, 8))
    time.sleep(pause)
    print("Wait: " + str(int(total)) + "s (active " + str(int(active)) + " + pause " + str(int(pause)) + ")")

def micro_pause():
    """Kratka mezirka mezi akcemi - 2-15s, obcas delsi."""
    if random.random() < 0.2:
        s = random.uniform(15, 30)
    else:
        s = random.uniform(2, 12)
    time.sleep(s)

def type_like(text):
    """Simulace psani - ale tady se nepouziva, jen prodleva."""
    time.sleep(random.uniform(1, 3))

user = os.environ["GH_USER"]
repo = os.environ["GH_REPO"]

try:
    url = "https://api.github.com/repos/" + user + "/" + repo + "/actions/runs?status=success&per_page=1"
    data = json.loads(urllib.request.urlopen(url).read())
    runs = data.get("workflow_runs", [])
    if runs:
        last = datetime.fromisoformat(runs[0]["updated_at"].replace("Z",""))
        if datetime.utcnow() - last < timedelta(hours=2.5):
            print("Mezera < 2,5h - skip"); exit()
except Exception as e:
    print("Gap check skipped: " + str(e))

def solve(page):
    if page.locator(".g-recaptcha").count():
        try:
            recaptcha.v2.solve(page)
        except Exception:
            from twocaptcha import TwoCaptcha
            sk = page.locator(".g-recaptcha").get_attribute("data-sitekey")
            token = TwoCaptcha("6513517f6ffdbda1686283f0bfda7d7d").recaptcha(
                sitekey=sk, url=page.url)["code"]
            page.evaluate("document.querySelector('textarea[name=\"g-recaptcha-response\"]').value = \"" + token + "\"")
    elif page.locator(".cf-turnstile").count():
        turnstile.solve(page)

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
            print("CAPTCHA OCR: " + digits)
            for d in digits:
                frame.locator("[id='" + d + "']").click()
                time.sleep(random.uniform(1.5, 5))
            frame.get_by_role("button", name="Ovirit").click()
            page.wait_for_timeout(random.randint(3000, 10000))
            break
        except Exception:
            continue

cfg_url = "https://raw.githubusercontent.com/" + user + "/" + repo + "/main/config.json"
cfg = json.loads(urllib.request.urlopen(cfg_url).read())

UA = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
]

with sync_playwright() as pw:
    page = pw.chromium.launch(
        headless=False,
        args=["--no-sandbox", "--disable-gpu"]
    ).new_page()
    page.set_extra_http_headers({
        "User-Agent": random.choice(UA),
        "Accept-Language": random.choice(["cs-CZ,cs;q=0.9", "en-US,en;q=0.9", "cs,en;q=0.8"])
    })

    for i, site in enumerate(cfg["sites"]):
        if i > 0:
            human_wait(120, 600)
        # Nacteni - jako by clovek cital
        page.goto(site["url"], timeout=45000)
        page.wait_for_timeout(random.randint(4000, 12000))
        # Scroll jako by clovek listoval
        for _ in range(random.randint(1, 3)):
            page.mouse.wheel(0, random.randint(150, 500))
            time.sleep(random.uniform(1, 4))
        # CAPTCHA
        solve(page)
        # Mezirka pred akci
        micro_pause()
        # Akce
        for act in site["actions"]:
            micro_pause()
            eval(act)
            time.sleep(random.uniform(1, 4))
        # Mezirka po akci
        time.sleep(random.uniform(3, 10))

    page.close()   
