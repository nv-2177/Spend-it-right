"""Orchestrator: the three agents feed one table; the optimiser turns it into a plan."""
from functools import lru_cache
import numpy as np, pandas as pd
import joblib
from . import data, model, audit, trends, optimiser, brief
from .optimiser import rupees

class Planner:
    def __init__(self, path=data.DATA, as_of=None, models=None):
        c, p, g = data.load(path)
        self.path = path
        self.source = data.source(path)
        as_of = pd.Timestamp(as_of) if as_of is not None else p.published_at.max() + pd.Timedelta(days=1)
        self.posts = p[p.published_at < as_of]
        self.growth = g[g.week < as_of]
        self.creators = data.followers_at(c, g, as_of)
        self.as_of = as_of
        self.models = models or model.fit(model.features(c, p, g))
        rows = model.upcoming(c, p, g, as_of)
        pred = model.predict(self.models, rows)
        t = audit.audit(self.creators, self.posts, self.growth, comments=data.comments(path))
        t = t.loc[t.index.intersection(rows.index)].copy()
        for name, z in pred.items():
            t = t.join(pd.DataFrame(z, index=rows.index, columns=[f"{name}{q}" for q in (10, 50, 90)]))
            t[f"{name}_usual"] = np.expm1(rows[model.TARGETS[name][1]].reindex(t.index))
        # Only creators who are still posting can be bought.
        recent = self.posts[self.posts.published_at >= as_of - pd.Timedelta(days=90)].creator_id.unique()
        t = t[t.index.isin(recent)]
        t["emerging"] = audit.emerging(self.creators, self.posts).reindex(t.index).fillna(False).astype(bool)
        t["price"] = c.set_index("creator_id").price.reindex(t.index)
        t["alias"] = c.set_index("creator_id").alias.reindex(t.index)
        self.base = t
        self.brand = audit.BrandIndex(self.posts)
        self.ids = {a: int(i) for i, a in t.alias.items()}
        self.share = trends.weekly_share(self.posts, min_creators=15)
        self.overall = trends.forecast(self.share) if self.share.shape[1] else pd.DataFrame()
        self._minimum = {}

    def minimum_budget(self, product):
        """Smallest budget a new plan for this product can work with, under the default limits."""
        if product not in self._minimum:
            cons = {"categories": brief.PRODUCTS[product][0]}
            self._minimum[product] = optimiser.minimum_budget(self.table(product), cons)
        return self._minimum[product]

    # ---- Trend Scout ----
    @lru_cache(maxsize=16)
    def campaign_trends(self, product):
        """Forecasts for tags that creators in the campaign's categories actually use."""
        cats = brief.PRODUCTS[product][0]
        ids = self.creators.creator_id[self.creators.category.isin(cats)]
        share = trends.weekly_share(self.posts[self.posts.creator_id.isin(ids)], min_creators=8)
        if not share.shape[1]:
            return self.overall, self.overall
        words = set(brief.PRODUCTS[product][1].split())
        top = list(share.mean().sort_values(ascending=False).index[:40])
        related = [t for t in share.columns if t not in top and any(w in t for w in words)]
        niche = trends.forecast(share, top + related[:10])
        return niche, niche

    # ---- Influencer Intel + Campaign Auditor ----
    @lru_cache(maxsize=16)
    def table(self, product):
        t = self.base.copy()
        t["fit"] = self.brand.fit(brief.PRODUCTS[product][1]).reindex(t.index).fillna(0.5)
        t["unsafe"] = self.brand.unsafe.reindex(t.index)
        t.loc[t.unsafe.str.len() > 0, "fit"] = 0.5
        t["trend"] = trends.creator_factor(self.posts, self.campaign_trends(product)[0]).reindex(t.index).fillna(1)
        return t

    def rising_tags(self, product, cid):
        niche = self.campaign_trends(product)[0]
        rising = set(niche.index[niche.label == "rising"])
        last = self.posts[self.posts.creator_id == cid].tail(20)
        return sorted(rising & set(" ".join(last.hashtags).split()))[:4]

    def explain(self, product, t, cid):
        r = t.loc[cid]
        change = r.views50 / max(r.views_usual, 1) - 1
        why = [f"Expected {int(r.views50):,} views per post (range {int(r.views10):,} to {int(r.views90):,}), {change:+.0%} against their recent typical post",
               f"Brand-fit factor {r.fit:.2f} of 1, from the words in recent titles and tags",
               f"About {rupees(r.price / max(r.views50, 1) * 1000)} per 1,000 expected views at the simulated price"]
        tags = self.rising_tags(product, cid)
        if tags:
            why.append("Uses rising tags: " + ", ".join(tags))
        if r.emerging:
            why.append("Emerging: recent views are up at least 15%")
        wrong = ["The real price is higher than the simulated one", "The audience is not the target age group (audience data is unavailable)"]
        if r.n < 30:
            wrong.append(f"Only {int(r.n)} posts of history")
        if r.risk != "low":
            wrong.append("Manual review finds the flagged pattern is not genuine audience behaviour")
        if r.views90 > 6 * max(r.views10, 1):
            wrong.append("Their results swing widely, so one post can land far from the middle estimate")
        return why, wrong

    def row(self, product, t, cid, posts):
        r = t.loc[cid]
        why, wrong = self.explain(product, t, cid)
        return dict(id=int(cid), alias=r.alias, category=r.category, followers=int(r.followers), posts=int(posts),
                    price=int(r.price), spend=int(posts * r.price), risk=r.risk, flags=r["flags"], unsafe=r.unsafe,
                    fit=round(float(r.fit), 2), why=why, wrong=wrong,
                    **{k: [int(r[f"{k}10"]), int(r[f"{k}50"]), int(r[f"{k}90"])] for k in ("views", "likes", "comments")})

    def excluded_because(self, product, t, cid, res):
        """Plain reasons a creator is not in the plan."""
        c, r = res["constraints"], t.loc[cid]
        if cid in c["excluded"]:
            return "You removed this creator."
        if c["categories"] and r.category not in c["categories"]:
            return f"Category '{r.category}' is outside this campaign ({', '.join(c['categories'])})."
        if r.risk == "high" and c["avoid_high"]:
            return "High authenticity risk: held for manual review. " + " ".join(f"{f}." for f in r["flags"])
        if c["low_risk_only"] and r.risk != "low":
            return f"This version allows low-risk creators only; this one is {r.risk}."
        if r.price > c["max_share"] * c["budget"]:
            return f"One post ({rupees(r.price)}) is above the cap of {c['max_share']:.0%} of budget per creator."
        forced = optimiser.solve(t, {**c, "pinned": c["pinned"] + [cid]})
        if not forced["ok"]:
            return "No plan including this creator satisfies every limit."
        change = forced["score"] / res["score"] - 1
        return (f"Others give more predicted value for the money. Forcing this creator in changes plan value by {change:+.1%} "
                f"(expected {int(r.views50):,} views per post at {rupees(r.price)}, risk {r.risk}, brand fit {r.fit:.2f}).")

    def plan(self, product, constraints):
        t = self.table(product)
        res = optimiser.solve(t, constraints)
        if not res["ok"]:
            return res
        c = res["constraints"]
        rows = sorted((self.row(product, t, cid, k) for cid, k in res["posts"].items()), key=lambda x: -x["spend"])
        # What was given up: the strongest eligible creators left out.
        pool = t[~t.index.isin(list(res["posts"]) + c["excluded"])]
        if c["categories"]:
            pool = pool[pool.category.isin(c["categories"])]
        if c["low_risk_only"]:
            pool = pool[pool.risk == "low"]
        left = optimiser.score(t, c).reindex(pool.index)
        sacrificed = []
        affordable = left[pool.price <= c["max_share"] * c["budget"]]  # real alternatives, not just unaffordable ones
        for cid in list(affordable.nlargest(3).index) + list(pool.views50[pool.risk == "high"].nlargest(1).index):
            r = pool.loc[cid]
            sacrificed.append({"alias": r.alias, "id": int(cid), "why": self.excluded_because(product, t, cid, res)})
        niche = self.campaign_trends(product)[0]
        order = niche.assign(rank=niche.label.map({"rising": 0, "stable": 1, "saturated": 2, "declining": 3})
                             ).sort_values(["rank", "share_next"], ascending=[True, False])
        keep = pd.concat([order[order.label == "rising"].head(6), order[order.label == "saturated"].head(2),
                          order[order.label == "declining"].head(3), order[order.label == "stable"].head(3)])
        eligible = t if not c["categories"] else t[t.category.isin(c["categories"])]
        agents = {
            "trend_scout": f"Forecast {len(niche)} tags used in {', '.join(c['categories'] or ['all categories'])}: "
                           f"{(niche.label == 'rising').sum()} rising, {(niche.label == 'declining').sum()} declining.",
            "influencer_intel": f"Predicted the next post of {len(eligible):,} active creators in the campaign categories.",
            "auditor": f"Of those, {(eligible.risk == 'high').sum()} high risk, {(eligible.risk == 'medium').sum()} medium, "
                       f"{(eligible.risk == 'uncertain').sum()} uncertain (too little history).",
            "optimiser": f"Chose {len(rows)} creators and {sum(r['posts'] for r in rows)} posts under the spending limits.",
        }
        themes = [f"#{tag}" for tag in order.index[order.label == "rising"][:4]]
        return dict(ok=True, rows=rows, spend=int(res["spend"]), budget=c["budget"], reserve=int(c["budget"] - res["spend"]),
                    totals=optimiser.simulate(t, res["posts"]), sacrificed=sacrificed, constraints=c, agents=agents,
                    themes=themes, categories=c["categories"],
                    trends=[dict(tag=tag, **{k: v for k, v in r.items() if k != "rank"}) for tag, r in keep.to_dict("index").items()],
                    source=self.source, data_end=str(self.posts.published_at.max().date()))

    def scenarios(self, product, constraints):
        """Three choices for the same campaign, and the follower-count strategy at the same budget for reference."""
        t = self.table(product)
        base = {**optimiser.DEFAULTS, **constraints}
        options = {"Balanced": {"engagement": 0.5, "low_risk_only": False},
                   "Engagement first": {"engagement": 0.9, "low_risk_only": False},
                   "Lower risk": {"engagement": 0.5, "low_risk_only": True}}
        out = []
        for name, change in options.items():
            res = optimiser.solve(t, {**base, **change})
            if res["ok"]:
                out.append({**self._summary(name, t, res["posts"], base), "changes": change})
            else:
                out.append({"name": name, "failed": res["why"], "changes": change})
        pool = t[t.category.isin(base["categories"])] if base["categories"] else t
        pool = pool[~pool.index.isin(base["excluded"])]
        followed = optimiser.greedy(t, pool.followers.sort_values(ascending=False).index, base)
        return out, self._summary("Most-followed strategy", t, followed, base)

    def _summary(self, name, t, posts, c):
        rows = sorted((dict(id=int(i), alias=t.alias[i], posts=int(n), spend=int(n * t.price[i]), risk=t.risk[i])
                       for i, n in posts.items()), key=lambda x: -x["spend"])
        return {"name": name, "budget": int(c["budget"]), "spend": sum(r["spend"] for r in rows), "creators": len(rows),
                "posts": sum(r["posts"] for r in rows), "rows": rows,
                **{f"{level}_risk": sum(r["risk"] == level for r in rows) for level in ("high", "medium")},
                **optimiser.simulate(t, posts)}

    def creator_list(self, product, constraints, chosen):
        """Every creator in the campaign's categories, with what the plan did about them."""
        c = {**optimiser.DEFAULTS, **constraints}
        t = self.table(product)
        if c["categories"]:
            t = t[t.category.isin(c["categories"])]
        return [dict(id=int(i), alias=r.alias, category=r.category, followers=int(r.followers), price=int(r.price),
                     views=[int(r.views10), int(r.views50), int(r.views90)], likes=int(r.likes50), risk=r.risk,
                     fit=round(float(r.fit), 2), posts=chosen.get(int(i), 0), pinned=int(i) in c["pinned"],
                     excluded=int(i) in c["excluded"]) for i, r in t.iterrows()]

    def detail(self, product, cid):
        t = self.table(product)
        r = t.loc[cid]
        hist = self.posts[self.posts.creator_id == cid].tail(30)
        growth = self.growth[self.growth.creator_id == cid].tail(52)
        why, wrong = self.explain(product, t, cid)
        return dict(ok=True, id=int(cid), alias=r.alias, category=r.category, risk=r.risk, flags=r["flags"],
                    checklist=audit.checklist(r), unsafe=r.unsafe, why=why, wrong=wrong,
                    history=[{"date": str(d.date()), "views": int(v), "likes": int(l)} for d, v, l in zip(hist.published_at, hist.views, hist.likes)],
                    followers=[{"week": str(w.date()), "followers": int(f)} for w, f in zip(growth.week, growth.followers)],
                    predicted={k: [int(r[f"{k}10"]), int(r[f"{k}50"]), int(r[f"{k}90"])] for k in ("views", "likes", "comments")})

def load_planner(path=data.DATA):
    """Everything needed on a fresh copy: generate the data, train and evaluate, then load."""
    from . import evaluate  # evaluate imports this module
    data.ensure(path)
    model_file = path / "model.joblib"
    saved = joblib.load(model_file) if model_file.exists() else None  # written by sir.evaluate on this machine
    if not saved or saved["source"] != data.source(path) or saved["features"] != model.FEATURES or not (path / "metrics.json").exists():
        print("Training models and evaluating them (about a minute, first run only)...", flush=True)
        evaluate.run(path)
        saved = joblib.load(model_file)
    return Planner(path=path, models=saved["models"])
