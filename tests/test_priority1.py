"""Priority 1: nothing breaks. Requests, error states, explanations and every button."""
import re, time
import numpy as np, pandas as pd, pytest
from fastapi.testclient import TestClient
from sir import brief, llm, optimiser, trends
from sir.server import make_app

EXAMPLE = ("We are launching a sunscreen product targeting college students aged 18–24. Our total campaign budget is ₹10,00,000. "
           "Prioritize authentic creators with strong engagement rather than just high follower counts.")

@pytest.fixture(scope="module")
def client(planner, tmp_path_factory):
    return TestClient(make_app(planner, db=tmp_path_factory.mktemp("p1") / "p.db"), raise_server_exceptions=False)

def make(client, text=EXAMPLE, **extra):
    return client.post("/api/plan", json={"brief": text, **extra}).json()

def say(client, plan, text):
    return client.post("/api/revise", json={"plan_id": plan["plan_id"], "text": text}).json()

@pytest.mark.parametrize("text,product", [("sun cream for summer", "sunscreen"), ("a new smartphone", "phone"), ("wireless earbuds", "headphones"),
                                          ("our coffee brand", "coffee"), ("सनस्क्रीन लॉन्च", "sunscreen"), ("new sneakers", "shoe")])
def test_other_words_for_products(text, product):
    assert brief.parse(text)["product"] == product

def test_a_product_without_a_preset_uses_chosen_categories(client):
    first = make(client, "Launching our water filter, budget 5 lakh")
    assert not first["ok"] and first["needs_categories"]
    r = make(client, "Launching our water filter for hostel students, budget 5 lakh", categories=["education", "food"], brand="Aqua")
    assert r["ok"] and r["requirements"]["product"] == "other" and r["requirements"]["brand"] == "Aqua"
    assert {x["category"] for x in r["rows"]} <= {"education", "food"} and "water" in r["constraints"]["words"]
    assert client.get(f"/api/plans/{r['plan_id']}/scenarios").json()["ok"]
    assert client.get(f"/api/plans/{r['plan_id']}/creators/{r['rows'][0]['id']}").json()["ok"]
    assert say(client, r, "Reduce the budget to ₹3,00,000")["ok"]

def test_authenticity_preference_is_applied_and_audience_is_stated(client):
    r = make(client)
    assert r["constraints"]["authentic_first"] and r["requirements"]["audience"] == ["college students"]
    assert any("Audience" in u["what"] for u in r["unavailable"])
    t = pd.DataFrame(dict(views50=[1000.0, 1000], likes50=[50.0, 50], comments50=[1.0, 1], risk=["low", "medium"],
                          fit=1.0, trend=1.0, emerging=False))
    normal, strict = optimiser.score(t, optimiser.DEFAULTS), optimiser.score(t, {**optimiser.DEFAULTS, "authentic_first": True})
    assert strict.iloc[1] / strict.iloc[0] == pytest.approx(0.4) and normal.iloc[1] / normal.iloc[0] == pytest.approx(0.7)

@pytest.mark.parametrize("text,budget", [("increase the budget by ₹2,00,000", 1_200_000), ("reduce the budget by 20%", 800_000),
                                         ("reduce the budget by 2 lakh", 800_000), ("Reduce the budget to ₹6,00,000.", 600_000)])
def test_relative_and_absolute_budget_changes(text, budget):
    cons, done = brief.revise(text, {"budget": 1_000_000}, {})
    assert cons["budget"] == budget and done

def test_goal_and_negation_in_words():
    for text, weight in (("Change the objective to brand awareness", 0.2), ("Prioritize engagement instead of reach.", 0.8),
                         ("balance reach and engagement", 0.5)):
        assert brief.revise(text, {"budget": 1}, {})[0]["engagement"] == weight
    assert brief.revise("don't favour emerging creators", {"budget": 1}, {})[0]["emerging"] is False

def test_questions_are_answered_and_never_change_the_plan(client):
    r = make(client)
    last, left = r["rows"][-1]["alias"], r["sacrificed"][0]["alias"]
    lower = say(client, r, f"Why was {last} assigned a lower budget?")
    chosen = say(client, r, f"Why was {last} selected?")
    assert lower["ok"] and lower["answer"] != chosen["answer"] and "post(s) at ₹" in lower["answer"]
    for q in ("How confident are you?", "What alternatives were sacrificed?", "What could prove this plan wrong?"):
        assert say(client, r, q)["ok"], q
    odd = say(client, r, "What is the weather?")
    assert not odd["ok"] and odd["unchanged"]
    missing = say(client, r, "Remove Creator 9999")
    assert not missing["ok"] and missing["unchanged"] and "9999" in missing["why"]
    # The typed answer and the plan page give the same figure for the same creator.
    assert r["sacrificed"][0]["why"] in say(client, r, f"Why was {left} not selected?")["answer"]

def test_why_not_never_claims_a_better_plan_was_missed(client):
    r = make(client)
    for s in r["sacrificed"]:
        assert not re.search(r"by \+\d", s["why"])

def test_scenarios_differ_or_say_so(client):
    r = make(client)
    found = client.get(f"/api/plans/{r['plan_id']}/scenarios").json()["scenarios"]
    plans = [tuple((x["id"], x["posts"]) for x in s["rows"]) for s in found if "rows" in s]
    assert len(set(plans)) >= 2
    for s in found:
        if "rows" in s:
            assert bool(s["same_as"]) == (plans.count(tuple((x["id"], x["posts"]) for x in s["rows"])) > 1 and
                                          s is not next(o for o in found if o.get("rows") == s["rows"]))

def test_single_aim_scenarios_do_what_their_name_says(client):
    r = make(client)
    found = {s["name"]: s for s in client.get(f"/api/plans/{r['plan_id']}/scenarios").json()["scenarios"]}
    for budget in (600_000, 2_000_000):
        p = client.post("/api/replan", json={"plan_id": r["plan_id"], "changes": {"budget": budget}}).json()
        found = {s["name"]: s for s in client.get(f"/api/plans/{p['plan_id']}/scenarios").json()["scenarios"]}
        assert found["Reach first"]["views"][1] >= 0.97 * found["Balanced"]["views"][1]

def test_unsafe_creators_are_held_back(client, planner):
    r = make(client)
    t = planner.table("sunscreen", r["constraints"])
    assert not any(t.unsafe[x["id"]] for x in r["rows"])

def test_saturated_tags_are_detected():
    steady = np.full(104, 0.30) + np.random.default_rng(0).normal(0, 0.004, 104)
    share = pd.DataFrame({"big": steady, **{f"small{i}": np.full(104, 0.02) for i in range(6)}})
    assert trends.forecast(share, ["big"]).label["big"] == "saturated"

def test_bad_requests_get_a_json_reason(client):
    for url, body in (("/api/plan", {"brief": "x" * 5000}), ("/api/replan", {"plan_id": 1, "changes": {"budget": -1}}),
                      ("/api/revise", {"plan_id": "a"}), ("/api/replan", {"plan_id": 1, "changes": {"categories": []}})):
        assert client.post(url, json=body).status_code == 422
    assert not client.post("/api/revise", json={"plan_id": 10**6, "text": "why"}).json()["ok"]
    assert not client.post("/api/approve", json={"plan_id": 10**6}).json()["ok"]
    assert not client.get("/api/diff?before=1&after=1000000").json()["ok"]
    assert client.get("/api/plans/1000000").status_code == 404
    assert client.get("/api/plans/1/creators/99999999").status_code == 404

def test_a_server_fault_is_reported_as_json(client, planner, monkeypatch):
    monkeypatch.setattr(planner, "plan", lambda *a: 1 / 0)
    r = client.post("/api/plan", json={"brief": EXAMPLE})
    assert r.status_code == 500 and "Nothing was changed" in r.json()["why"]

@pytest.mark.parametrize("fault", [TimeoutError("slow"), OSError("offline"), ValueError("garbage"), TypeError("odd shape")])
def test_a_failing_language_model_falls_back_to_rules(monkeypatch, fault):
    def broken(*a, **k):
        raise fault
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    monkeypatch.setattr(llm.urllib.request, "urlopen", broken)
    r = brief.parse("something unusual, budget 5 lakh")
    assert r["budget"] == 500_000 and r["product"] is None and r["read_by"] == "rules"

def test_every_replan_is_under_three_seconds(client):
    r = make(client)
    slowest = 0
    for changes in ({"budget": 600_000}, {"engagement": 0.9}, {"emerging": True}, {"max_creators": 6}, {"low_risk_only": True},
                    {"reserve": 0.2}, {"budget": 2_000_000}, {"product": "phone"}):
        t = time.perf_counter()
        assert client.post("/api/replan", json={"plan_id": r["plan_id"], "changes": changes}).json()["ok"], changes
        slowest = max(slowest, time.perf_counter() - t)
    assert slowest < 3, f"{slowest:.1f}s"

def test_every_button_on_every_page(page):
    """Press each button once, on each page. Nothing may throw, and no request may fail on the server."""
    bad = []
    page.on("response", lambda r: r.status >= 500 and bad.append(r.url))
    page.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text and bad.append(m.text))
    nav = lambda n: page.get_by_role("navigation", name="Sections").get_by_role("button", name=n).click()
    idle = lambda: (page.wait_for_timeout(150), page.wait_for_function("!document.querySelector('.spinner')"))
    page.get_by_role("button", name="Create plan").click()
    page.get_by_test_id("results").wait_for()
    pressed = 0
    for name in ("Brief", "Plan", "Creators", "Compare", "History"):
        nav(name); idle()
        for i in range(80):
            buttons = page.locator("main button:visible, main summary:visible")
            if i >= buttons.count():
                break
            b = buttons.nth(i)
            if b.is_disabled() or b.get_attribute("aria-disabled") == "true":
                continue
            b.click(); idle(); pressed += 1
            if page.locator("dialog[open]").count():
                page.keyboard.press("Escape"); idle()
            if not page.url.endswith("#" + name.lower()):
                nav(name); idle()
    assert pressed > 40 and not bad, bad

def test_the_box_follows_a_new_brief_after_a_plan(page):
    page.get_by_label("Campaign brief").fill("Sunscreen launch, budget 5 lakh")
    page.wait_for_function("document.querySelector('input[type=number]').value === '500000'")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_test_id("results").wait_for()
    page.wait_for_timeout(800)
    page.get_by_role("navigation", name="Sections").get_by_role("button", name="Brief").click()
    page.get_by_label("Campaign brief").fill("Sunscreen launch, budget 10 lakh")
    page.wait_for_function("document.querySelector('input[type=number]').value === '1000000'")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_test_id("results").wait_for()
    assert page.get_by_test_id("ask-budget").count() == 0

def test_a_solver_timeout_is_retried_not_reported_as_impossible(monkeypatch):
    real, limits = optimiser.milp, []
    def slow_first(objective, options, **kw):
        limits.append(options["time_limit"])
        if options["time_limit"] < 1:
            return type("Stopped", (), {"x": None, "status": 1})()
        return real(objective, options=options, **kw)
    monkeypatch.setattr(optimiser, "milp", slow_first)
    t = pd.DataFrame(dict(views50=1000.0, likes50=50.0, comments50=1.0, price=20_000.0, risk="low", fit=1.0, trend=1.0,
                          emerging=False, followers=1000, category=["beauty", "food"] * 4))
    assert optimiser.solve(t, {"budget": 500_000})["ok"] and max(limits) == 30
