"""Public static build smoke test. Uses disposable Edge profiles and keeps no user data."""
from pathlib import Path
import json
import re
import sys
from playwright.sync_api import sync_playwright

base = sys.argv[1].rstrip("/") + "/"
out = Path(__file__).resolve().parent / "private/qa" / sys.argv[2]
out.mkdir(parents=True, exist_ok=True)


def exercise(browser, width, height):
    mobile = width < 600
    page = browser.new_page(viewport=dict(width=width, height=height), is_mobile=mobile, has_touch=mobile,
                            reduced_motion="reduce")
    errors, clips = [], []
    page.set_default_timeout(30000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(r.status) if r.status >= 400 else None)
    page.on("request", lambda r: clips.append(r.url)
            if (r.resource_type == "media" and not r.url.startswith("blob:"))
            or r.url.endswith((".mp4", ".vtt", ".webm")) or "/api/" in r.url else None)

    def check(name):
        page.wait_for_load_state("networkidle")
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
        assert not errors, errors
        # The public host can inject a blank 1px frame outside the React app.
        for frame in page.locator("iframe").all():
            assert frame.evaluate("f => !f.closest('#root') && !f.src && f.offsetWidth<=1 && f.offsetHeight<=1")
        page.screenshot(path=out / f"{width}-{name}.png", animations="disabled")
        print(width, name, "OK", flush=True)

    page.goto(base, wait_until="networkidle")
    check("home")
    for link in page.get_by_role("link").all():
        assert not re.search(r"(?:view=|/)(?:winter|demo|recording)(?:$|[#?])", link.get_attribute("href"))
    assert not page.locator("video").count()
    assert not clips
    assert not re.search(r"pasta|Laura|halwa", page.locator("main").inner_text(), re.I)
    credits = page.get_by_role("link", name="Credits and licenses")
    notice = page.request.get(credits.evaluate("link => link.href"))
    assert notice.ok
    for attribution in ("Virasat contributors", "react-dom", "@fontsource-variable/fraunces",
                        "Northampton Community Television", "CC BY 3.0"):
        assert attribution in notice.text(), attribution
    brand = page.get_by_role("banner").get_by_role("link", name="Virasat, home")
    nav = page.get_by_role("navigation", name="Main")
    assert brand.locator("img").evaluate("image => image.naturalWidth > 0")
    assert nav.get_by_role("link").all_text_contents() == ["Home", "My cookbook", "Create recipe"]
    for link in nav.get_by_role("link").all():
        bounds = link.bounding_box()
        assert bounds["height"] >= 44 and bounds["x"] + bounds["width"] <= width
    if not mobile:
        page.keyboard.press("Tab")
        assert page.locator(".skip-link").evaluate("a => a === document.activeElement")
        page.keyboard.press("Enter")
        assert page.locator("main").evaluate("m => m === document.activeElement")
    create = nav.get_by_role("link", name="Create recipe")
    create.tap() if mobile else create.click()
    page.wait_for_url(base + "?view=upload")
    page.get_by_role("link", name="View setup on GitHub").wait_for()
    check("setup")
    nav.get_by_text("My cookbook").click()
    page.get_by_text("Nothing saved yet").wait_for()
    check("empty")
    for route in ("winter", "demo", "recording"):
        page.goto(base + "?view=" + route, wait_until="networkidle")
        page.get_by_role("heading", name=re.compile("retired")).wait_for()
        assert not page.locator("video,#root iframe").count()
    page.goto(base + "?view=recipe", wait_until="networkidle")
    page.get_by_role("link", name="View setup on GitHub").wait_for()
    assert not page.locator("video,input[type=file]").count()

    # These fixtures are injected only into this disposable browser, never the export.
    for source, filename in (("winter", "winter"), ("recording", "pasta")):
        original = json.loads((Path(__file__).parent / "contracts" / (filename + ".json")).read_text(encoding="utf8"))
        title = "परिवार की रसोई " + "Kitchen" * 20
        entry = dict(version=1, source=source, id=source, updatedAt=100, original=original,
                     edits=dict(title=title, memory="", cook="", steps=[]))
        page.evaluate("e => localStorage.setItem('virasat:family:v1:'+e.id, JSON.stringify(e))", entry)
        page.goto(base + "?view=vault/" + source, wait_until="networkidle")
        page.get_by_role("heading", name=title, exact=True).wait_for()
        # Keep the live region mounted for later save confirmations, without
        # painting an empty notification above the recipe on first open.
        assert page.locator(".family-notice:empty").evaluate("el => el.offsetHeight === 0")
        assert not page.locator("video").count()
        if source == "recording":
            page.get_by_role("link", name="CC BY 3.0").wait_for()
        assert not page.locator("input[type=file]").count()
        check("legacy-" + source)
        nav.get_by_text("My cookbook").click()
        page.get_by_role("link", name=title, exact=True).wait_for()
        page.get_by_role("button", name=re.compile("^Remove ")).click()
        page.get_by_role("button", name="Keep it").click()
        page.get_by_role("button", name=re.compile("^Remove ")).click()
        page.get_by_role("button", name="Remove recipe").click()
        page.reload(wait_until="networkidle")
        page.get_by_text("Nothing saved yet").wait_for()
    assert not clips, clips
    nav.get_by_text("Home").click()
    page.get_by_role("link", name="See how it works").click()
    page.wait_for_url(base + "?view=walkthrough")
    page.get_by_role("link", name="CC BY 3.0").wait_for()
    player = page.locator("video")
    player.wait_for()
    page.wait_for_function("""() => {
        const v = document.querySelector('video');
        return v.readyState >= 2 && v.textTracks[0]?.cues?.length && Math.abs(v.currentTime-30.88)<.1;
    }""")
    page.locator(".tour__times button").first.click()
    page.wait_for_function("document.querySelector('video').currentTime > 31.1", timeout=8000)
    page.get_by_role("button", name="Watch the action").click()
    page.wait_for_function("Math.abs(document.querySelector('video').currentTime-68.43)<.1")
    page.get_by_text("stirring", exact=True).wait_for()
    check("walkthrough")
    page.get_by_role("button", name="Add your note").click()
    page.get_by_role("button", name="0:45").click()
    page.wait_for_function("document.querySelector('video').currentTime > 45.7", timeout=8000)
    player.evaluate("v=>v.pause()")
    page.get_by_role("textbox").fill("Two cups of each flour")
    check("answer")
    page.get_by_role("button", name="Save to My cookbook").click()
    page.wait_for_url(base + "?view=vault/*")
    page.reload(wait_until="networkidle")
    assert not page.locator("video").count()
    page.get_by_role("button", name=re.compile("^Step 3:")).click()
    page.get_by_text("Two cups of each flour", exact=True).first.wait_for()
    check("saved")
    page.goto(base + "?view=vault", wait_until="networkidle")
    search = page.get_by_role("searchbox")
    search.fill("nonexistentword")
    page.locator(".vault-card").wait_for(state="detached")
    search.fill("cups")
    page.locator(".vault-card").filter(has_text="family answers").wait_for()
    check("search")
    assert base + "laura-pasta.mp4" in clips
    assert all(url in (base + "laura-pasta.mp4", base + "laura-en.vtt") for url in clips), clips
    assert not errors, errors
    page.close()


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    for dimensions in [(390, 844), (1366, 768), (320, 680)]:
        exercise(browser, *dimensions)
    browser.close()
