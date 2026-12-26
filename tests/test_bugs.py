"""One test or more for each reported bug."""
import re
import numpy as np, pandas as pd, pytest
from sir import optimiser

BRIEF = re.compile("brief|What are you promoting", re.I)

def nav(page, name):
    page.get_by_role("navigation", name="Sections").get_by_role("button", name=name).click()

def make_plan(page):
    page.get_by_label(BRIEF).first.fill("Sunscreen launch, budget ₹10,00,000")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_test_id("results").wait_for()

def assert_not_actionable(page):
    """The old plan is gone or marked out of date, and cannot be approved or downloaded."""
    nav(page, "Plan")
    stale = page.get_by_test_id("results").count() == 0 or page.get_by_test_id("stale").is_visible()
    assert stale, "old results are still shown as current"
    for name in (re.compile("^Approve", re.I),):
        for b in page.get_by_role("button", name=name).all():
            assert b.is_disabled(), "approve is still enabled"
    for link in page.get_by_role("link", name=re.compile("Download|Export|PDF|CSV")).all():
        assert not link.get_attribute("href") or link.get_attribute("aria-disabled") == "true", "download is still enabled"

# 1 ----------------------------------------------------------------------------------------------
def test_failed_request_does_not_leave_the_old_plan_current(page):
    make_plan(page)
    nav(page, "Brief")
    page.get_by_label(re.compile("Budget in rupees")).fill("1000")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_text(re.compile("budget", re.I)).and_(page.get_by_role("alert")).or_(page.get_by_role("status")).first.wait_for()
    page.wait_for_timeout(1500)
    assert_not_actionable(page)

# 2 ----------------------------------------------------------------------------------------------
def test_editing_the_brief_marks_the_plan_out_of_date(page):
    make_plan(page)
    nav(page, "Brief")
    page.get_by_label(BRIEF).first.fill("We have a snack brand")
    assert_not_actionable(page)

def test_the_budget_that_wins_is_stated(page):
    page.get_by_label(BRIEF).first.fill("Sunscreen launch, budget ₹10,00,000")
    page.get_by_label(re.compile("Budget in rupees")).fill("500000")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_test_id("results").wait_for()
    note = page.get_by_test_id("budget-source").inner_text()
    assert "5,00,000" in note and "10,00,000" in note

# 3 ----------------------------------------------------------------------------------------------
def test_suggestions_only_name_creators_on_the_page(page):
    make_plan(page)
    box = page.get_by_label(re.compile("Change or question"))
    offered = box.get_attribute("placeholder") + " " + " ".join(page.get_by_test_id("suggestion").all_inner_texts())
    named = set(re.findall(r"Creator \d{4}", offered))
    shown = set(re.findall(r"Creator \d{4}", page.get_by_test_id("results").inner_text()))
    assert named and named <= shown

# 4 ----------------------------------------------------------------------------------------------
def creators(prices, category=None):
    n = len(prices)
    return pd.DataFrame(dict(views50=np.linspace(1000, 9000, n), likes50=np.linspace(100, 900, n), comments50=10,
                             price=np.array(prices, float), risk="low", fit=1.0, trend=1.0, emerging=False,
                             followers=1000, category=category or ["beauty", "food"] * (n // 2)))

@pytest.mark.parametrize("seed", range(8))
def test_cap_applies_to_total_spend_per_creator(seed):
    rng = np.random.default_rng(seed)
    t = creators(rng.integers(5_000, 90_000, 12))
    budget = int(rng.integers(150_000, 600_000))
    r = optimiser.solve(t, {"budget": budget, "max_share": 0.3})
    if r["ok"]:
        assert max(k * t.price[i] for i, k in r["posts"].items()) <= 0.3 * budget + 1e-6

def test_blocked_plan_names_the_limit_and_the_smallest_budget():
    t = creators([20_000] * 8)
    r = optimiser.solve(t, {"budget": 1000})
    assert not r["ok"]
    assert "30%" in r["why"] and "₹300" in r["why"] and "₹20,000" in r["why"]
    least = r["min_budget"]
    assert optimiser.solve(t, {"budget": least})["ok"]
    assert not optimiser.solve(t, {"budget": least - 100})["ok"]
    assert f"₹{least:,}" in r["why"]

def test_blocked_by_minimum_number_of_creators():
    t = creators([20_000] * 8)
    r = optimiser.solve(t, {"budget": 70_000})  # one post fits the cap (21,000) but four do not fit 90%
    assert not r["ok"] and "at least 4 creators" in r["why"] and r["min_budget"] == 88_900

def test_cheap_creators_are_not_lost_when_the_budget_is_small():
    """The shortlist keeps the cheapest creators, even when hundreds of others score better."""
    n = 400
    t = creators([200_000] * (n - 6) + [2_000] * 6)
    t.loc[n - 6:, ["views50", "likes50"]] = 1
    t.loc[: n - 7, "views50"] = 10**6
    assert optimiser.solve(t, {"budget": 20_000})["ok"]
