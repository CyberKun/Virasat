"""Exercise real local full generation, gallery photo inference and persistence.

Uses a fresh Chromium profile per video. Never writes clips, model replies,
screenshots or browser storage. The default server must be running locally.
"""
import argparse
from pathlib import Path
import re
import time

from playwright.sync_api import sync_playwright


def validate(browser, video, photo, at, hindi, jobs=False):
    page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url

    page.set_default_timeout(60000)
    prefix = "/api/local-jobs/" if jobs else "/api/"

    def completed(submission, timeout):
        assert submission.status == 202
        if submission.url.endswith("/analyze"):
            page.wait_for_function("window.analysisId !== undefined")
            job_id = page.evaluate("window.analysisId")
        else:
            job_id = submission.json()["id"]
        page.wait_for_function("id => window.jobResult?.id === id", arg=job_id, timeout=timeout)
        view = page.evaluate("window.jobResult")
        assert view.get("status") == "done", view.get("error")
        assert view["plan"]["function"] == "VirasatLocalFunction"
        return view["result"]
    if jobs:
        page.add_init_script("""
            const fetchOriginal = window.fetch;
            window.fetch = async (...args) => {
              const response = await fetchOriginal(...args);
              if (response.status === 200 && new URL(response.url).pathname.startsWith('/api/local-jobs/')) {
                const body = await response.clone().json();
                if (body.id && !body.active) window.jobResult = body;
              }
              return response;
            };
        """)
    # Chrome may evict the body of a large upload from DevTools. Observe the
    # real XHR load event without replacing the request or changing the result.
    page.add_init_script("""
        const send = XMLHttpRequest.prototype.send;
        XMLHttpRequest.prototype.send = function (...args) {
          this.addEventListener('load', () => {
            if (new URL(this.responseURL).pathname === '/api/analyze')
              window.analysis = JSON.parse(this.responseText);
            if (new URL(this.responseURL).pathname === '/api/local-jobs/analyze')
              window.analysisId = JSON.parse(this.responseText).id;
          });
          return send.apply(this, args);
        };
    """)
    page.goto("http://127.0.0.1:5173/upload", wait_until="networkidle")
    page.locator("input[type=file]").first.set_input_files(video)
    if hindi:
        page.get_by_role("checkbox", name=re.compile("Hindi or Hinglish")).check()
    page.locator("summary").first.click()
    page.get_by_role("radio", name=re.compile("Full recipe")).check()
    start = time.monotonic()
    with page.expect_response("**" + prefix + "analyze", timeout=600000) as response:
        page.get_by_role("button", name="Create recipe", exact=True).click()
    result = response.value
    assert result.status == (202 if jobs else 200), result.status
    assert result.request.headers["x-virasat-mode"] == "full"
    if hindi:
        assert result.request.headers["x-virasat-language"] == "hi"
    if jobs:
        data = completed(result, 600000)
    else:
        page.wait_for_function("window.analysis !== undefined")
        data = page.evaluate("window.analysis")
    assert not data["sample"] and not data.get("draft"), data.get("draft")
    steps = data["steps"]
    assert steps and all(s["instruction"] and s["cue"] and s["evidence"] for s in steps)
    page.wait_for_url("**/recipe")
    fits()
    print(f"Full recipe in {time.monotonic()-start:.1f}s, {len(steps)} steps, "
          f"{len(data.get('measurements', []))} screen readings", flush=True)
    index = min(range(len(steps)), key=lambda i: min(abs(e["at"] - at) for e in steps[i]["evidence"]))
    page.locator(".stepper button").nth(index).click()
    start = time.monotonic()
    with page.expect_response("**" + prefix + "check", timeout=180000) as response:
        page.get_by_test_id("gallery-input").set_input_files(photo)
    result = response.value
    assert result.status == (202 if jobs else 200), result.status
    assert result.request.post_data_json["step"]["id"] == steps[index]["id"]
    check = completed(result, 180000) if jobs else result.json()
    assert check["decision"] in ("uncertain", "correct", "proceed", "continue")
    assert check["reason"] and check["action"]
    card = page.locator(".result")
    card.wait_for()
    assert card.get_attribute("data-decision") == check["decision"]
    assert check["reason"] in card.text_content()
    fits()
    assert not re.search("no answer|incomplete answer|unreadable answer", check["reason"], re.I)
    print(f"Photo for step {index+1} in {time.monotonic()-start:.1f}s, {check['decision']}", flush=True)

    page.get_by_role("button", name="Save a family copy").click()
    title = "सर्दियों की रसोई · Winter kitchen"
    page.get_by_role("textbox", name=re.compile("Recipe title", re.I)).fill(title)
    fits()
    page.get_by_role("button", name="Save corrections").click()
    page.wait_for_url("**/vault/*")
    page.reload(wait_until="networkidle")
    assert page.locator(".stepper button").count() == len(steps)
    assert not page.locator("video").count()
    fits()
    saved = page.evaluate("""JSON.parse(localStorage.getItem(
        'virasat:family:v1:' + location.pathname.split('/').pop()))""")
    assert [s["evidence"] for s in saved["original"]["steps"]] == [s["evidence"] for s in steps]
    assert saved["edits"]["title"] == title and saved["original"]["title"] == data["title"]
    assert saved["original"].get("measurements", []) == data.get("measurements", [])
    print("Reopened with original evidence", flush=True)
    nav = page.get_by_role("navigation", name="Main")
    nav.get_by_text("My cookbook").click()
    search = page.get_by_role("searchbox")
    search.fill("no-such-title")
    page.locator(".vault__nomatch").wait_for()
    search.fill("सर्दियों")
    page.get_by_role("combobox", name="Sort by").select_option("title")
    fits()
    page.get_by_role("link", name=title, exact=True).click()
    page.get_by_role("heading", name=title, exact=True).wait_for()
    nav.get_by_text("My cookbook").click()
    remove = page.get_by_role("button", name=re.compile("^Remove "))
    remove.click()
    page.get_by_role("button", name="Keep it").click()
    remove.click()
    page.get_by_role("button", name="Remove recipe").click()
    page.get_by_text("Nothing saved yet").wait_for()
    page.reload(wait_until="networkidle")
    page.get_by_text("Nothing saved yet").wait_for()
    assert not errors, errors
    print("Bilingual correction, search, sort, cancel and remove passed", flush=True)
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("photo", type=Path)
    parser.add_argument("--at", type=float, required=True, help="timestamp in seconds for the nearest step")
    parser.add_argument("--hindi", action="store_true")
    parser.add_argument("--jobs", action="store_true", help="verify both SAM-gated job plans and results")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            validate(browser, **vars(args))
        finally:
            browser.close()
