"""Public static build smoke test. Uses disposable Edge profiles and keeps no user data."""
from pathlib import Path
import re
import sys
from playwright.sync_api import sync_playwright

base = sys.argv[1].rstrip("/") + "/"
out = Path("private/qa") / sys.argv[2]
out.mkdir(parents=True, exist_ok=True)


def exercise(browser, width, height):
    mobile = width < 600
    page = browser.new_page(viewport=dict(width=width, height=height), is_mobile=mobile, has_touch=mobile)
    errors, clips = [], []
    page.set_default_timeout(10000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(r.status) if r.status >= 400 else None)
    page.on("request", lambda r: clips.append(r.url) if r.url.endswith(".mp4") else None)

    def click(role, name):
        element = page.get_by_role(role, name=name, exact=isinstance(name, str))
        element.tap() if mobile else element.click()

    def check(name):
        page.wait_for_load_state("networkidle")
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
        assert not errors, errors
        page.screenshot(path=out / f"{width}-{name}.png", animations="disabled")
        print(width, name, "OK", flush=True)

    page.goto(base, wait_until="networkidle")
    check("home")
    credits = page.get_by_role("link", name="Credits and licenses")
    notice = page.request.get(credits.evaluate("link => link.href"))
    assert notice.ok
    for attribution in ("Virasat contributors", "Northampton Community Television", "CC BY 3.0"):
        assert attribution in notice.text(), attribution
    brand = page.get_by_role("link", name="Virasat, home")
    nav = page.get_by_role("navigation", name="Main")
    assert brand.locator("img").evaluate("image => image.naturalWidth > 0")
    assert brand.bounding_box()["x"] + brand.bounding_box()["width"] <= nav.bounding_box()["x"]
    for link in nav.get_by_role("link").all():
        bounds = link.bounding_box()
        assert bounds["height"] >= 44 and bounds["x"] + bounds["width"] <= width
    click("button", "Reduced")
    page.get_by_text("The spatula leaves a trail.").wait_for()
    click("link", "Explore gajar ka halwa")
    page.get_by_text("Step 6 of 14").wait_for()
    check("winter")
    assert page.get_by_role("link", name=re.compile("YouTube · 1:38")).get_attribute("href").endswith("&t=98s")
    page.locator("summary").first.click()
    assert page.locator(".label-readings li").count() == 7
    check("amounts")
    page.locator("summary").first.click()
    click("button", "Cook along")
    if mobile:
        click("button", "Next →")
    else:
        page.keyboard.press("ArrowRight")
    page.get_by_text("Step 7 of 14").wait_for()
    click("button", "Leave cook along")
    click("button", re.compile("^Step 8:"))
    check("sugar")
    page.get_by_role("textbox").fill("Family test note")
    click("button", "Review & save family copy")
    page.get_by_label("Recipe title", exact=True).fill("QA halwa")
    click("button", "Save corrections")
    page.wait_for_url("**?view=vault/*")
    page.reload(wait_until="networkidle")
    click("link", "Vault")
    page.get_by_text("Anyone using this browser profile", exact=False).wait_for()
    click("link", "QA halwa")
    click("button", re.compile("^Step 8:"))
    page.get_by_text("Family test note", exact=True).wait_for()
    check("saved")
    assert not clips, clips
    click("link", "Try the pan check")
    click("button", re.compile("Example: too wet"))
    page.get_by_text("Not yet. Keep going.").wait_for()
    click("button", re.compile("Example: ready"))
    click("button", "Go to next step")
    page.get_by_text("Step 3 of 3").wait_for()
    check("demo")
    click("link", "Real clip")
    page.wait_for_function("document.querySelector('.recipe__media video')?.currentTime > 67")
    click("button", "← Back")
    page.wait_for_function("document.querySelector('.recipe__media video').currentTime < 67")
    check("recording")
    for route in ("upload", "recipe"):
        page.goto(base + "?view=" + route, wait_until="networkidle")
        page.get_by_role("link", name="View local setup on GitHub").wait_for()
        assert not page.locator("video, input[type=file]").count()
        assert not errors, errors
    click("link", "Explore gajar ka halwa")
    page.get_by_text("Step 6 of 14").wait_for()
    assert not errors, errors
    print(width, "local setup links OK", flush=True)
    page.close()


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    for dimensions in [(390, 844), (1366, 768), (320, 680)]:
        exercise(browser, *dimensions)
    browser.close()
