"""The data behind each interface feature."""
import csv, io
import pytest
from fastapi.testclient import TestClient
from sir.server import make_app

@pytest.fixture(scope="module")
def client(planner, tmp_path_factory):
    return TestClient(make_app(planner, db=tmp_path_factory.mktemp("api") / "p.db"))

@pytest.fixture
def plan(client):
    r = client.post("/api/plan", json={"brief": "sunscreen launch, budget ₹10,00,000"}).json()
    assert r["ok"]
    return r

def replan(client, plan, **changes):
    return client.post("/api/replan", json={"plan_id": plan["plan_id"], "changes": changes}).json()

def creators(client, plan):
    return client.get(f"/api/plans/{plan['plan_id']}/creators").json()["creators"]

def test_structured_changes(client, plan):
    r = replan(client, plan, budget=600_000, max_creators=5, reserve=0.2)
    assert r["ok"] and r["parent"] == plan["plan_id"] and r["spend"] <= 480_000 and len(r["rows"]) <= 5
    assert r["requirements"]["budget_from"] == "your change" and r["changes"]
    phone = replan(client, plan, product="phone")
    assert phone["ok"] and phone["categories"] == ["tech", "gaming"] and phone["requirements"]["product"] == "phone"
    assert client.post("/api/replan", json={"plan_id": plan["plan_id"], "changes": {"reserve": 5}}).status_code == 422
    assert client.post("/api/replan", json={"plan_id": plan["plan_id"], "changes": {"product": "rocket"}}).status_code == 422

def test_pin_exclude_and_creator_list(client, plan):
    before = creators(client, plan)
    assert {c["id"] for c in before if c["posts"]} == {r["id"] for r in plan["rows"]}
    out = plan["rows"][0]["id"]
    spare = next(c for c in before if not c["posts"] and c["risk"] != "high" and c["price"] < 100_000)
    r = replan(client, plan, excluded=[out], pinned=[spare["id"]])
    assert r["ok"]
    ids = [x["id"] for x in r["rows"]]
    assert spare["id"] in ids and out not in ids
    marks = {c["id"]: c for c in creators(client, r)}
    assert marks[out]["excluded"] and marks[spare["id"]]["pinned"]
    detail = client.get(f"/api/plans/{r['plan_id']}/creators/{out}").json()
    assert detail["selected"] == 0 and detail["not_selected"] == "You removed this creator."

def test_blocked_change_reports_a_budget(client, plan):
    r = replan(client, plan, budget=1000)
    assert not r["ok"] and r["min_budget"] > 1000 and "Per-creator cap" in r["why"]

def test_three_scenarios(client, plan):
    d = client.get(f"/api/plans/{plan['plan_id']}/scenarios").json()
    assert [s["name"] for s in d["scenarios"]] == ["Balanced", "Engagement first", "Lower risk", "Reach first", "Spread wider"]
    low = d["scenarios"][2]
    assert all(row["risk"] == "low" for row in low["rows"]) and low["medium_risk"] == 0
    assert d["reference"]["name"] == "Most-followed strategy"
    used = replan(client, plan, **low["changes"])
    assert [(x["id"], x["posts"]) for x in used["rows"]] == [(x["id"], x["posts"]) for x in low["rows"]]

def test_history_and_differences(client, plan):
    smaller = replan(client, plan, budget=600_000)
    listed = {v["plan_id"]: v for v in client.get("/api/plans").json()["plans"]}
    assert listed[smaller["plan_id"]]["parent"] == plan["plan_id"] and listed[plan["plan_id"]]["budget"] == 1_000_000
    opened = client.get(f"/api/plans/{plan['plan_id']}").json()
    assert opened["rows"] == plan["rows"] and opened["requirements"]["brief_text"].startswith("sunscreen")
    d = client.get(f"/api/diff?before={plan['plan_id']}&after={smaller['plan_id']}").json()
    assert d["budget"] == [1_000_000, 600_000] and d["views"] == [plan["totals"]["views"][1], smaller["totals"]["views"][1]]
    for row in d["creators"]:
        assert row["before"] != row["after"]

def test_approved_version_never_changes(client, plan):
    client.post("/api/approve", json={"plan_id": plan["plan_id"]})
    draft = replan(client, plan)
    assert draft["ok"] and draft["plan_id"] != plan["plan_id"] and not draft["approved"]
    locked = client.get(f"/api/plans/{plan['plan_id']}").json()
    assert locked["approved"] and locked["rows"] == plan["rows"]

def test_exports(client, plan):
    pdf = client.get(f"/api/plans/{plan['plan_id']}/export.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    text = client.get(f"/api/plans/{plan['plan_id']}/export.csv").content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert [r["creator"] for r in rows] == [r["alias"] for r in plan["rows"]]
    assert sum(int(r["budget_inr"]) for r in rows) == plan["spend"]
    assert rows[0]["data"] == "simulated" and rows[0]["price_basis"] == "simulated" and rows[0]["audience"] == "unknown"
    assert client.get("/api/plans/99999/export.pdf").status_code == 404

def test_money_is_written_the_indian_way(client, plan):
    assert any("₹10,00,000" in c or "₹6,00,000" in c for c in replan(client, plan, budget=600_000)["changes"])
