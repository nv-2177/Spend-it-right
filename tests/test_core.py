import pandas as pd, pytest
from fastapi.testclient import TestClient
from sir import brief, optimiser, model, data, audit

def table():
    n = 12
    t = pd.DataFrame(dict(views50=range(1000, 1000 + 1000 * n, 1000), likes50=range(100, 100 + 100 * n, 100), comments50=10,
                          followers=range(1000, 1000 * n + 1, 1000), price=20000.0, risk="low", fit=1.0, trend=1.0,
                          emerging=False, category=["beauty", "food"] * 6))
    t.loc[11, "risk"] = "high"
    return t

def test_budget_exclusions_and_risk():
    r = optimiser.solve(table(), dict(budget=300000, excluded=[10]))
    assert r["ok"] and r["spend"] <= 270000
    assert 10 not in r["posts"] and 11 not in r["posts"]
    assert 4 <= len(r["posts"]) <= 10 and max(r["posts"].values()) <= 3

def test_impossible_budget_is_explained():
    r = optimiser.solve(table(), dict(budget=1000))
    assert not r["ok"] and r["why"]

def test_worked_example():
    t = pd.DataFrame(dict(views50=[30000, 10000], likes50=[1500, 500], comments50=0, risk="low",
                          fit=[0.9, 1], trend=[1.1, 1], emerging=False))
    assert optimiser.score(t, optimiser.DEFAULTS)[0] == pytest.approx(1.5 * 0.9 * 1.1)

def test_brief_and_revisions():
    b = brief.parse("Sunscreen for students aged 18–24, budget ₹10,00,000, engagement and awareness")
    assert (b["product"], b["budget"], b["audience_age"]) == ("sunscreen", 1000000, [18, 24])
    assert brief.parse("10 lakh for a phone")["budget"] == 1000000
    assert brief.parse("something")["missing"] == ["product", "budget"]
    assert brief.money("a budget phone for ages 18-24") is None
    assert brief.money("budget phone for ages 18-24, ₹6,00,000") == 600000
    assert brief.money("our budget is 500000") == 500000
    assert brief.revise("can you cut it to 6 lakh?", {}, {})[0]["budget"] == 600000
    c, done = brief.revise("remove creator 7, at most 5 creators and a 20% reserve", {}, {"Creator 0007": 3})
    assert c["excluded"] == [3] and c["max_creators"] == 5 and c["reserve"] == 0.2 and len(done) == 3
    assert brief.revise("make it nicer", {}, {})[1] == []

def test_comment_check():
    assert audit.check_comments(["nice"] * 8 + ["great video"] * 4)["status"] == "review"
    varied = [f"the part about topic {w} helped me" for w in "abcdefghijkl"]
    assert audit.check_comments(varied)["status"] == "no concern seen"
    assert audit.check_comments(["nice"])["status"] == "uncertain"

def test_emerging_handles_short_histories():
    c = pd.DataFrame(dict(creator_id=[1, 2], followers=[5000, 5000]))
    p = pd.DataFrame(dict(creator_id=[1] * 30 + [2] * 4, views=[10] * 20 + [100] * 10 + [50] * 4))
    assert audit.emerging(c, p).to_dict() == {1: True, 2: False}

def test_features_never_see_the_current_or_later_posts(tmp_path):
    data.make_synthetic(12, out=tmp_path)
    c, p, g = data.load(tmp_path)
    before = model.features(c, p, g)
    changed, later = p.copy(), g.copy()
    cut = p.published_at.quantile(0.5)
    changed.loc[changed.published_at >= cut, ["views", "likes", "comments"]] = 10**6
    later.loc[later.week >= cut, "followers"] = 10**7
    after = model.features(c, changed, later)
    early = before.published_at <= cut
    pd.testing.assert_frame_equal(before.loc[early, model.FEATURES], after.loc[early, model.FEATURES])

def test_end_to_end(tmp_path):
    from sir.core import Planner
    from sir.server import make_app
    data.make_synthetic(150, out=tmp_path)
    client = TestClient(make_app(Planner(path=tmp_path), db=tmp_path / "p.db"))
    r = client.post("/api/plan", json={"brief": "sunscreen launch, budget ₹10,00,000"}).json()
    assert r["ok"] and r["spend"] <= 900000 and r["totals"]["views"][0] <= r["totals"]["views"][2]
    pid, first = r["plan_id"], r["rows"][0]
    assert client.get(f"/api/plans/{pid}/creators/{first['id']}").json()["checklist"]
    assert len(client.get(f"/api/plans/{pid}/scenarios").json()["scenarios"]) == 3
    q = client.post("/api/revise", json={"plan_id": pid, "text": f"why was {first['alias']} selected?"}).json()
    assert q["ok"] and first["alias"] in q["answer"]
    again = client.post("/api/revise", json={"plan_id": pid, "text": f"reduce the budget to ₹6,00,000 and remove {first['alias']}"}).json()
    assert again["ok"] and again["spend"] <= 540000 and first["id"] not in [x["id"] for x in again["rows"]]
    assert client.post("/api/approve", json={"plan_id": again["plan_id"]}).json()["ok"]
    assert "APPROVED" in client.get(f"/api/plans/{again['plan_id']}/report").text
    assert "draft" in client.get(f"/api/plans/{pid}/report").text
    assert not client.post("/api/plan", json={"brief": "hello"}).json()["ok"]
