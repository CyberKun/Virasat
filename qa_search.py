"""Opt-in local test. Fresh browser storage and synthetic cookbook only."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

fixtures = json.loads(Path("integrations/opensearch/fixtures/synthetic_cookbook.json").read_text(encoding="utf8"))
base = "http://127.0.0.1:5173"
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.set_default_timeout(20000)
    routes = []
    page.on("request", lambda r: routes.append(r.url) if "/api/local-search/" in r.url else None)
    page.goto(base, wait_until="networkidle")
    page.evaluate("""entries => entries.forEach(e =>
        localStorage.setItem("virasat:family:v1:" + e.id, JSON.stringify(e)))""", fixtures["entries"])
    page.goto(base + "/vault", wait_until="networkidle")
    page.get_by_text("About local search on this computer").click()
    page.get_by_label("Recipe titles").check()
    page.get_by_label("I understand what is copied",exact=False).check()
    assert not routes
    with page.expect_response("**/api/local-search/session") as created, page.expect_response("**/api/local-search/sync") as synced:
        page.get_by_text("Turn on local search",exact=True).click()
    assert created.value.status == 201 and synced.value.status == 200
    for doc in synced.value.request.post_data_json["docs"]:
        assert set(doc) <= {"title","originalTitle","id"}
    page.get_by_text("On. 4 recipes searchable",exact=False).wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    with page.expect_response("**/api/local-search/query") as hit:
        page.get_by_role("searchbox").fill("halwa")
    assert hit.value.json()["ids"] == ["fx-halwa"]
    with page.expect_response("**/api/local-search/revoke") as removed:
        page.get_by_text("Turn off and delete the copy").click()
    assert removed.value.json()["erased"] is True
    assert page.locator(".vault-card").count() == 1
    print("PASS consent, projection, real query, revocation and browser fallback")
    browser.close()
