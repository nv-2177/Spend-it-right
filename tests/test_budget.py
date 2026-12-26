"""One budget value: the brief and the box stay in step, and a workable minimum is always given."""
import re
import pytest
from fastapi.testclient import TestClient
from sir.server import make_app

BRIEF = "New phone for students, budget ₹6,00,000. Reach matters most."

@pytest.fixture(scope="module")
def client(planner, tmp_path_factory):
    return TestClient(make_app(planner, db=tmp_path_factory.mktemp("budget") / "p.db"))

def plan(client, **body):
    return client.post("/api/plan", json={"brief": BRIEF, **body}).json()

def check(client, **body):
    return client.post("/api/check", json={"brief": BRIEF, **body}).json()

def test_brief_budget_with_an_empty_box(client):
    r = plan(client)
    assert r["ok"] and r["budget"] == 600_000 and r["requirements"]["budget_from"] == "the brief"
    assert r["requirements"]["budget_box"] == 600_000

def test_a_conflicting_box_value_is_asked_about_not_used(client):
    before = client.get("/api/plans").json()["plans"]
    r = plan(client, budget=500_000)
    assert not r["ok"] and r["conflict"] and (r["brief_budget"], r["box_budget"]) == (600_000, 500_000)
    assert client.get("/api/plans").json()["plans"] == before
    box = plan(client, budget=500_000, budget_from="box")
    assert box["ok"] and box["budget"] == 500_000
    assert "₹5,00,000" in box["requirements"]["brief_text"] and "6,00,000" not in box["requirements"]["brief_text"]
    brief = plan(client, budget=500_000, budget_from="brief")
    assert brief["ok"] and brief["budget"] == 600_000

def test_14984(client):
    r = plan(client, budget=14984, budget_from="box")
    assert not r["ok"] and r["min_budget"] > 14984 and r["brief_budget"] == 600_000
    assert "30%" in r["why"] and "₹4,495" in r["why"]

def test_exact_minimum_and_one_rupee_below(client):
    least = check(client, budget=14984)["min_budget"]
    assert not check(client, budget=least - 1)["workable"] and check(client, budget=least)["workable"]
    assert plan(client, budget=least, budget_from="box")["ok"]
    below = plan(client, budget=least - 1, budget_from="box")
    assert not below["ok"] and below["min_budget"] == least

def test_later_changes_update_the_brief_too(client):
    first = plan(client)
    r = client.post("/api/replan", json={"plan_id": first["plan_id"], "changes": {"budget": 300_000}}).json()
    assert "₹3,00,000" in r["requirements"]["brief_text"] and r["requirements"]["budget_box"] == 300_000

# ---- in the browser -----------------------------------------------------------------------------
def brief_box(page):
    return page.get_by_label("Campaign brief"), page.get_by_label("Budget in rupees")

def assert_no_current_plan(page):
    page.get_by_role("navigation", name="Sections").get_by_role("button", name="Plan").click()
    assert page.get_by_test_id("results").count() == 0
    assert page.get_by_role("button", name="Approve").count() == 0 and page.get_by_role("link", name=re.compile("Export")).count() == 0
    page.get_by_role("navigation", name="Sections").get_by_role("button", name="Brief").click()

def test_box_follows_the_brief_and_shows_its_source(page):
    brief, box = brief_box(page)
    brief.fill(BRIEF)
    page.wait_for_function("document.querySelector('input[type=number]').value === '600000'")
    note = page.get_by_test_id("active-budget")
    note.get_by_text(re.compile("₹6,00,000, from the brief")).wait_for()
    brief.fill(BRIEF.replace("6,00,000", "4,00,000"))
    page.wait_for_function("document.querySelector('input[type=number]').value === '400000'")

def test_validation_while_typing_and_both_buttons(page):
    brief, box = brief_box(page)
    brief.fill(BRIEF)
    page.wait_for_function("document.querySelector('input[type=number]').value === '600000'")
    box.fill("14984")
    hint = page.get_by_test_id("budget-check")
    hint.get_by_text(re.compile("Too low")).wait_for()
    least = re.search(r"₹[\d,]+", hint.inner_text())[0]
    page.get_by_role("button", name="Create plan").click()
    ask = page.get_by_test_id("ask-budget")
    ask.get_by_role("button", name="Use ₹6,00,000 from brief").wait_for()
    ask.get_by_role("button", name="Use ₹14,984 from box").click()
    error = page.get_by_role("alert")
    error.get_by_role("button", name="Use ₹6,00,000 from brief").wait_for()
    assert error.get_by_role("button", name=f"Use minimum budget {least}").is_visible()
    assert_no_current_plan(page)
    page.get_by_role("alert").get_by_role("button", name=f"Use minimum budget {least}").click()
    page.get_by_test_id("results").wait_for()
    assert least in page.get_by_test_id("budget-source").inner_text()
    page.get_by_role("navigation", name="Sections").get_by_role("button", name="Brief").click()
    assert least in brief.input_value() and box.input_value() == re.sub(r"\D", "", least)

def test_use_the_brief_value_after_an_error(page):
    brief, box = brief_box(page)
    brief.fill(BRIEF)
    page.wait_for_function("document.querySelector('input[type=number]').value === '600000'")
    box.fill("14984")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_test_id("ask-budget").get_by_role("button", name="Use ₹14,984 from box").click()
    page.get_by_role("alert").get_by_role("button", name="Use ₹6,00,000 from brief").click()
    page.get_by_test_id("results").wait_for()
    assert "₹6,00,000" in page.get_by_test_id("budget-source").inner_text()
