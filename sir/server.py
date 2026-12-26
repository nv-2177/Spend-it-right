"""FastAPI server. Plans are versioned in SQLite; an approved version is never changed."""
import json, os, sqlite3, threading
from datetime import datetime, timezone
from contextlib import closing
from typing import Literal
from fastapi import FastAPI
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import data, brief, audit, llm, export
from .optimiser import rupees, score
from . import optimiser
from .core import load_planner

class BriefIn(BaseModel):
    brief: str = Field(max_length=4000)
    budget: int | None = Field(None, gt=0, le=10**10)
    product: str | None = None
    budget_from: Literal["brief", "box", "minimum"] | None = None

class CheckIn(BaseModel):
    brief: str = Field(max_length=4000)
    budget: int | None = Field(None, le=10**10)

class TextIn(BaseModel):
    plan_id: int
    text: str = Field(max_length=1000)

class ApproveIn(BaseModel):
    plan_id: int

class Changes(BaseModel):
    product: Literal[tuple(brief.PRODUCTS)] | None = None
    budget: int | None = Field(None, gt=0, le=10**10)
    engagement: float | None = Field(None, ge=0, le=1)
    max_creators: int | None = Field(None, ge=1, le=30)
    reserve: float | None = Field(None, ge=0, le=0.5)
    emerging: bool | None = None
    low_risk_only: bool | None = None
    pinned: list[int] | None = Field(None, max_length=50)
    excluded: list[int] | None = Field(None, max_length=500)

class ReplanIn(BaseModel):
    plan_id: int
    changes: Changes

class Store:
    def __init__(self, path):
        self.path = path
        with closing(self._open()) as db, db:
            db.execute("create table if not exists plans(id integer primary key, parent int, product text, body text, approved int default 0)")

    def _open(self):
        return sqlite3.connect(self.path)

    def save(self, product, result, parent=None):
        result = {**result, "schema": 3, "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        with closing(self._open()) as db, db:
            cur = db.execute("insert into plans(parent, product, body) values(?,?,?)", (parent, product, json.dumps(result)))
            return {**result, "plan_id": cur.lastrowid, "parent": parent, "approved": False}

    def get(self, plan_id):
        with closing(self._open()) as db:
            row = db.execute("select product, body, approved, parent from plans where id=?", (plan_id,)).fetchone()
        return None if not row else {"product": row[0], "body": json.loads(row[1]), "approved": bool(row[2]), "parent": row[3]}

    def all(self, limit=100):
        with closing(self._open()) as db:
            rows = db.execute("select id, parent, product, body, approved from plans order by id desc limit ?", (limit,)).fetchall()
        out = []
        for pid, parent, product, body, approved in rows:
            b = json.loads(body)
            if b.get("schema") == 3:  # versions saved by the first build lack the fields shown here
                out.append(dict(plan_id=pid, parent=parent, product=product, approved=bool(approved), created=b["created"],
                                budget=b["budget"], spend=b["spend"], creators=len(b["rows"]), views=b["totals"]["views"][1]))
        return out

    def approve(self, plan_id):
        with closing(self._open()) as db, db:
            return db.execute("update plans set approved=1 where id=?", (plan_id,)).rowcount == 1

def fail(why, **extra):
    return {"ok": False, "why": why, **extra}

def make_app(planner=None, db=None):
    planner = planner or load_planner()
    store = Store(db or planner.path / "plans.db")
    lock = threading.Lock()  # the planner's caches are shared between request threads
    app = FastAPI(title="Spend It Right")

    @app.get("/api/info")
    def info():
        report = planner.path / "metrics.json"
        return {"source": planner.source, "llm": llm.available(), "products": list(brief.PRODUCTS),
                "creators": len(planner.base), "metrics": json.loads(report.read_text()) if report.exists() else None}

    SOURCES = {"brief": "the brief", "box": "the budget box", "minimum": "the minimum budget"}

    @app.post("/api/check")
    def check(body: CheckIn):
        """Read the brief and budget box while the manager types. Nothing is saved."""
        with lock:
            req = brief.parse(body.brief)
            stated, box = req["budget"], body.budget if body.budget and body.budget > 0 else None
            active = box or stated
            least = planner.minimum_budget(req["product"]) if req["product"] else None
            return {"ok": True, "product": req["product"], "brief_budget": stated, "budget": active,
                    "conflict": bool(stated and box and stated != box), "min_budget": least,
                    "workable": None if not (active and least) else active >= least}

    @app.post("/api/plan")
    def plan(body: BriefIn):
        with lock:
            req = brief.parse(body.brief)
            stated, box = req["budget"], body.budget
            if body.product in brief.PRODUCTS:
                req["product"], req["categories"] = body.product, brief.PRODUCTS[body.product][0]
            chosen = body.budget_from
            if not chosen:
                if stated and box and stated != box:
                    return fail(f"The brief says {rupees(stated)} and the budget box says {rupees(box)}. Which should be used?",
                                conflict=True, brief_budget=stated, box_budget=box, requirements=req)
                chosen = "brief" if stated else "box"
            req["budget"] = stated if chosen == "brief" and stated else box or stated
            req["missing"] = [k for k in ("product", "budget") if not req[k]]
            if req["missing"]:
                ask = {"product": "what you are selling (" + ", ".join(brief.PRODUCTS) + ")", "budget": "the total budget, for example ₹5,00,000"}
                return fail("Please tell me " + " and ".join(ask[k] for k in req["missing"]) + ".", requirements=req)
            cons = {"budget": req["budget"], "engagement": req["engagement"], "categories": req["categories"]}
            res = planner.plan(req["product"], cons)
            if not res["ok"]:
                return {**res, "brief_budget": stated, "box_budget": box}
            # From here there is one budget: the brief and the box are rewritten to match it.
            req["budget_from"] = SOURCES["brief" if chosen == "box" and stated == req["budget"] else chosen]
            req["brief_text"] = brief.with_budget(body.brief, req["budget"])
            req["budget_box"] = req["budget"]
            res["requirements"] = req
            return store.save(req["product"], res)

    @app.post("/api/revise")
    def revise(body: TextIn):
        with lock:
            row = store.get(body.plan_id)
            if not row:
                return fail("Plan not found.")
            old, product = row["body"], row["product"]
            low = body.text.strip().lower()
            if low.startswith("why"):
                return answer(product, old, body.text)
            cons, done = brief.revise(body.text, old["constraints"], planner.ids)
            if not done and (low.startswith(("how", "what")) or low.endswith("?")):
                return answer(product, old, body.text)
            if not done:
                return fail(unchanged=True, why="I did not understand that change. The plan is unchanged. Try: reduce the budget to ₹6,00,000; remove Creator 0012; "
                            "prioritise engagement; favour emerging creators; at most 6 creators; keep a 20% reserve.")
            return apply(body.plan_id, row, product, cons, done)

    def apply(parent, row, product, cons, done):
        """Plan again with new constraints and save it as a new version; the old one is never touched."""
        old = row["body"]
        res = planner.plan(product, cons)
        if not res["ok"]:
            return res
        a, b = {r["alias"]: r["posts"] for r in old["rows"]}, {r["alias"]: r["posts"] for r in res["rows"]}
        res["changes"] = done + [f"{k}: {a.get(k, 0)} → {b.get(k, 0)} posts" for k in sorted(a.keys() | b.keys()) if a.get(k, 0) != b.get(k, 0)]
        res["changes"].append(f"Expected views: {old['totals']['views'][1]:,} → {res['totals']['views'][1]:,}")
        res["requirements"] = {**old["requirements"], "product": product, "budget": res["budget"],
                               "engagement": res["constraints"]["engagement"]}
        if res["budget"] != old["budget"]:
            res["requirements"].update(budget_from="your change", budget_box=res["budget"],
                                       brief_text=brief.with_budget(old["requirements"]["brief_text"], res["budget"]))
        return store.save(product, res, parent)

    @app.post("/api/replan")
    def replan(body: ReplanIn):
        with lock:
            row = store.get(body.plan_id)
            if not row:
                return fail("Plan not found.")
            new = body.changes.model_dump(exclude_none=True)
            product = new.pop("product", row["product"])
            cons = {**row["body"]["constraints"], **new}
            done = []
            if product != row["product"]:
                cons["categories"] = brief.PRODUCTS[product][0]
                done.append(f"Product set to {product}")
            words = {"budget": lambda v: f"Budget set to {rupees(v)}", "engagement": lambda v: f"Engagement weighted at {v:.0%}",
                     "max_creators": lambda v: f"At most {v} creators", "reserve": lambda v: f"Reserve set to {v:.0%}",
                     "emerging": lambda v: "Emerging creators boosted" if v else "Emerging boost off",
                     "low_risk_only": lambda v: "Low-risk creators only" if v else "Medium-risk creators allowed again"}
            before = row["body"]["constraints"]
            done += [words[k](v) for k, v in new.items() if k in words and before.get(k) != v]
            for key, on, off in (("pinned", "Pinned", "Unpinned"), ("excluded", "Excluded", "Allowed again")):
                if key in new:
                    now, was = set(new[key]), set(before.get(key, []))
                    names = planner.base.alias
                    done += [f"{on} {names.get(i, i)}" for i in sorted(now - was)] + [f"{off} {names.get(i, i)}" for i in sorted(was - now)]
            return apply(body.plan_id, row, product, cons, done)

    def answer(product, old, text):
        """Questions change nothing. They are answered from the plan's own numbers."""
        found = brief.aliases_in(text, planner.ids)
        if not found:
            return fail("Ask about a creator by number, for example: why was Creator 0012 not selected?")
        alias, cid = found[0]
        t = planner.table(product)
        chosen = {r["id"]: r for r in old["rows"]}
        if cid in chosen:
            r = chosen[cid]
            text = (f"{alias} is in the plan with {r['posts']} post(s), ₹{r['spend']:,}. " + ". ".join(r["why"]) +
                    ". This could prove wrong if: " + "; ".join(r["wrong"]).lower() + ".")
        else:
            res = {"constraints": old["constraints"], "score": plan_score(t, old)}
            text = f"{alias} is not in the plan. " + planner.excluded_because(product, t, cid, res)
        return {"ok": True, "answer": text, "creator_id": cid}

    def plan_score(t, old):
        c = {**optimiser.DEFAULTS, **old["constraints"]}
        s = score(t, c)
        return float(sum(s[r["id"]] * sum(c["decay"] ** k for k in range(r["posts"])) for r in old["rows"]))

    @app.post("/api/approve")
    def approve(body: ApproveIn):
        return {"ok": True, "plan_id": body.plan_id} if store.approve(body.plan_id) else fail("Plan not found.")

    @app.get("/api/plans")
    def history():
        return {"ok": True, "plans": store.all()}

    @app.get("/api/plans/{plan_id}")
    def one(plan_id: int):
        row = store.get(plan_id)
        if not row or row["body"].get("schema") != 3:
            return JSONResponse(fail("Plan not found."), status_code=404)
        return {**row["body"], "plan_id": plan_id, "parent": row["parent"], "approved": row["approved"]}

    @app.get("/api/diff")
    def diff(before: int, after: int):
        a, b = store.get(before), store.get(after)
        if not a or not b:
            return fail("Plan not found.")
        a, b = a["body"], b["body"]
        old, new = {r["alias"]: r for r in a["rows"]}, {r["alias"]: r for r in b["rows"]}
        people = [dict(alias=k, before=old.get(k, {}).get("posts", 0), after=new.get(k, {}).get("posts", 0),
                       spend_before=old.get(k, {}).get("spend", 0), spend_after=new.get(k, {}).get("spend", 0))
                  for k in sorted(old.keys() | new.keys())]
        return {"ok": True, "budget": [a["budget"], b["budget"]], "spend": [a["spend"], b["spend"]],
                **{k: [a["totals"][k][1], b["totals"][k][1]] for k in ("views", "likes", "comments")},
                "creators": [p for p in people if p["before"] != p["after"]]}

    @app.get("/api/plans/{plan_id}/scenarios")
    def scenarios(plan_id: int):
        row = store.get(plan_id)
        if not row:
            return fail("Plan not found.")
        with lock:
            options, reference = planner.scenarios(row["product"], row["body"]["constraints"])
            return {"ok": True, "scenarios": options, "reference": reference}

    @app.get("/api/plans/{plan_id}/creators")
    def creator_list(plan_id: int):
        row = store.get(plan_id)
        if not row:
            return fail("Plan not found.")
        with lock:
            chosen = {r["id"]: r["posts"] for r in row["body"]["rows"]}
            return {"ok": True, "creators": planner.creator_list(row["product"], row["body"]["constraints"], chosen)}

    @app.get("/api/plans/{plan_id}/export.{kind}")
    def download(plan_id: int, kind: Literal["csv", "pdf"]):
        row = store.get(plan_id)
        if not row or row["body"].get("schema") != 3:
            return JSONResponse(fail("Plan not found."), status_code=404)
        make, media = (export.to_csv, "text/csv") if kind == "csv" else (export.to_pdf, "application/pdf")
        return Response(make({**row, "id": plan_id}), media_type=media,
                        headers={"Content-Disposition": f'attachment; filename="plan-{plan_id}.{kind}"'})

    @app.get("/api/plans/{plan_id}/report", response_class=PlainTextResponse)
    def report(plan_id: int):
        row = store.get(plan_id)
        if not row:
            return PlainTextResponse("Plan not found.", status_code=404)
        return PlainTextResponse(markdown(plan_id, row), headers={"Content-Disposition": f'attachment; filename="plan-{plan_id}.md"'})

    @app.get("/api/plans/{plan_id}/creators/{creator_id}")
    def creator(plan_id: int, creator_id: int):
        row = store.get(plan_id)
        if not row or creator_id not in planner.base.index:
            return JSONResponse(fail("Creator not found."), status_code=404)
        with lock:
            old, product = row["body"], row["product"]
            out = planner.detail(product, creator_id)
            chosen = {r["id"]: r["posts"] for r in old["rows"]}
            out["selected"], out["not_selected"] = chosen.get(creator_id, 0), None
            if creator_id not in chosen:
                t = planner.table(product)
                out["not_selected"] = planner.excluded_because(product, t, creator_id, {"constraints": old["constraints"], "score": plan_score(t, old)})
            return out

    dist = data.ROOT / "web" / "dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return app

def markdown(plan_id, row):
    p, q = row["body"], row["body"]["requirements"]
    rng = lambda x: f"{x[1]:,} ({x[0]:,} to {x[2]:,})"
    lines = [f"# Campaign plan, version {plan_id} ({'APPROVED' if row['approved'] else 'draft'})", "", "**Simulated data**", "",
             f"Product: {row['product']} | Objectives: {', '.join(q['objectives']) or 'not stated'} | Engagement weight: {q['engagement']:.0%}",
             f"Budget: ₹{p['budget']:,} | Spend: ₹{p['spend']:,} | Reserve: ₹{p['reserve']:,}",
             f"Expected views: {rng(p['totals']['views'])}", f"Expected likes: {rng(p['totals']['likes'])}",
             f"Expected comments: {rng(p['totals']['comments'])}", "", f"Content themes: {', '.join(p['themes']) or 'no rising tag found'}", "",
             "| Creator | Posts | Budget | Views per post | Risk |", "|---|---|---|---|---|"]
    lines += [f"| {r['alias']} | {r['posts']} | ₹{r['spend']:,} | {rng(r['views'])} | {r['risk']} |" for r in p["rows"]]
    for r in p["rows"]:
        lines += ["", f"## {r['alias']}"] + [f"- {w}" for w in r["why"] + r["flags"]] + ["", "Could be wrong if:"] + [f"- {w}" for w in r["wrong"]]
    lines += ["", "## Left out"] + [f"- {s['alias']}: {s['why']}" for s in p["sacrificed"]]
    lines += ["", "## Limits of this plan", f"- Data: {p['source']['name']}, posts up to {p['data_end']}.",
              "- All creators, posts and prices are simulated. Audience age and location are unknown.",
              "- Risk flags are reasons to review, not proof of fraud."]
    return "\n".join(lines) + "\n"

if __name__ == "__main__":
    import uvicorn
    print("Loading data and agents...")
    uvicorn.run(make_app(), host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 8000)), log_level="warning")
