"""The interactive features, in the browser."""
import re

def start(page):
    page.get_by_role("button", name="Create plan").click()
    page.get_by_test_id("results").wait_for()

def nav(page, name):
    page.get_by_role("navigation", name="Sections").get_by_role("button", name=name).click()

def version(page):
    return int(re.search(r"Version (\d+)", page.locator(".pagehead small").first.inner_text())[1])

def wait_new_version(page, before):
    page.wait_for_function("v => { const m = document.querySelector('.pagehead small')?.textContent.match(/Version (\\d+)/);"
                           " return m && +m[1] !== v && !document.querySelector('.spinner') }", arg=before)

def test_chip_slider_and_undo(page):
    start(page)
    first = version(page)
    chip = page.get_by_label("Max creators")
    chip.fill("5")
    chip.press("Enter")
    wait_new_version(page, first)
    assert page.get_by_label("Max creators").input_value() == "5"
    second = version(page)
    page.get_by_label("Budget slider").focus()
    for _ in range(5):
        page.keyboard.press("ArrowLeft")
    wait_new_version(page, second)
    assert "9,50,000" in page.get_by_test_id("budget-source").inner_text()
    page.get_by_role("button", name="Undo").click()
    page.wait_for_function("v => document.querySelector('.pagehead small').textContent.includes('Version ' + v + ' ')", arg=second)

def test_search_sort_pin_exclude(page):
    start(page)
    nav(page, "Creators")
    page.get_by_label("Show").select_option("all")
    page.locator("tbody tr").first.wait_for()
    total = page.locator("tbody tr").count()
    name = page.locator("tbody tr b").first.inner_text()
    page.get_by_label("Search creators").fill(name)
    assert page.locator("tbody tr").count() == 1 < total
    before = version(page)
    page.get_by_role("button", name=f"Exclude {name}").click()
    wait_new_version(page, before)
    page.get_by_role("button", name=f"Exclude {name}").and_(page.locator("[aria-pressed=true]")).wait_for()
    page.get_by_label("Search creators").fill("zzz")
    page.get_by_text("No creator matches these filters.").wait_for()
    page.get_by_role("button", name="Clear filters").click()
    page.get_by_label("Sort by").select_option("price")
    page.locator("th[aria-sort=descending]", has_text="Price per post").wait_for()

def test_scenarios_lock_and_history(page):
    start(page)
    nav(page, "Compare")
    for name in ("Balanced", "Engagement first", "Lower risk"):
        page.get_by_role("region", name=name).wait_for()
    page.get_by_role("button", name="Approve").click()
    page.get_by_text("This version is locked.").wait_for()
    nav(page, "Plan")
    assert page.get_by_label("Max creators").is_disabled() and page.get_by_label("Budget slider").is_disabled()
    approved = version(page)
    page.get_by_role("button", name="Start a new draft").click()
    wait_new_version(page, approved)
    nav(page, "History")
    page.get_by_role("button", name="Differences").first.click()
    page.get_by_role("heading", name=re.compile(r"Version \d+ to version \d+")).wait_for()
    for kind in ("PDF", "CSV"):
        nav(page, "Plan")
        with page.expect_download() as d:
            page.get_by_role("link", name=f"Export {kind}").click()
        assert d.value.suggested_filename.endswith(kind.lower())

def test_empty_and_server_down_states(page):
    nav(page, "Plan")
    page.get_by_role("heading", name="No plan yet").wait_for()
    page.route("**/api/plan", lambda route: route.abort())
    nav(page, "Brief")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_text("The server did not answer.").wait_for()
