"""Orchestrator: the three agents feed one table; the optimiser turns it into a plan."""
import hashlib
from pathlib import Path
import numpy as np, pandas as pd
import joblib
from . import data, model, audit, trends, optimiser, brief
from .optimiser import rupees

# What the statement asks for that this data cannot support, with the reason. Shown in the app, never estimated.
UNAVAILABLE = [
    ("Audience match (age, location, interests)", "The data has no audience ages, locations or interests."),
    ("Unique reach", "Only views are recorded, so one person seeing two posts counts twice."),
    ("Shares", "Share counts are not recorded."),
    ("Real prices", "No public price list exists here; prices are generated from follower bands."),
    ("Past campaign results", "No record of earlier brand campaigns exists."),
    ("Trained fraud classifier", "No verified fraud labels. The planted labels match the rules, so a classifier would only learn the rules back."),
    ("Language-model reading of comments", "Not available offline; comments are checked with repetition and generic-text patterns."),
    ("Accuracy on real creators", "All creators and posts are simulated."),
]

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
        self._minimum, self._trends, self._tables = {}, {}, {}

    @staticmethod
    def campaign(product, cons=None):
        """(categories, brand-fit words) of a campaign. A product without a preset brings its own."""
        cons = cons or {}
        preset = brief.PRODUCTS.get(product, ([], ""))
        return tuple(sorted(cons.get("categories") or preset[0])), cons.get("words") or preset[1]

    def minimum_budget(self, product, cons=None):
        """Smallest budget a new plan for this campaign can work with, under the default limits."""
        key = self.campaign(product, cons)
        if key not in self._minimum:
            self._minimum[key] = optimiser.minimum_budget(self.table(product, cons), {"categories": list(key[0])})
        return self._minimum[key]

    def warm(self, cache=None):
        """Forecast the trends of every preset product, so a first plan does not wait for them."""
        source = (self.source, str(self.as_of), code_stamp())
        saved = joblib.load(cache) if cache and cache.exists() else None  # written by this app on this machine
        if saved and saved["source"] == source:
            self._trends.update(saved["trends"])
        else:
            for product in brief.PRODUCTS:
                self.campaign_trends(product)
            if cache:
                joblib.dump({"source": source, "trends": self._trends}, cache)

    # ---- Trend Scout ----
    def campaign_trends(self, product, cons=None):
        """Forecasts for tags that creators in the campaign's categories actually use."""
        key = self.campaign(product, cons)
        if key not in self._trends:
            cats, text = key
            ids = self.creators.creator_id[self.creators.category.isin(cats)]
            share = trends.weekly_share(self.posts[self.posts.creator_id.isin(ids)], min_creators=8)
            if not share.shape[1]:
                self._trends[key] = self.overall
            else:
                words = set(text.split())
                top = list(share.mean().sort_values(ascending=False).index[:40])
                related = [t for t in share.columns if t not in top and any(w in t for w in words)]
                self._trends[key] = trends.forecast(share, top + related[:10])
        return self._trends[key]

    def category_momentum(self):
        """Median views per post in each category: last 8 weeks against the 8 weeks before."""
        end = self.posts.published_at.max()
        cat = self.posts.creator_id.map(self.creators.set_index("creator_id").category)
        weeks = (end - self.posts.published_at).dt.days // 7
        new = self.posts[weeks < 8].groupby(cat[weeks < 8]).views.median()
        old = self.posts[(weeks >= 8) & (weeks < 16)].groupby(cat[(weeks >= 8) & (weeks < 16)]).views.median()
        return (new / old - 1).dropna()

    # ---- Influencer Intel + Campaign Auditor ----
    def table(self, product, cons=None):
        key = self.campaign(product, cons)
        if key not in self._tables:
            t = self.base.copy()
            t["fit"] = self.brand.fit(key[1]).reindex(t.index).fillna(0.5)
            t["unsafe"] = self.brand.unsafe.reindex(t.index)
            t.loc[t.unsafe.str.len() > 0, "fit"] = 0.5
            t["trend"] = trends.creator_factor(self.posts, self.campaign_trends(product, cons)).reindex(t.index).fillna(1)
            self._tables[key] = t
        return self._tables[key]

    def rising_tags(self, product, cid, cons=None):
        niche = self.campaign_trends(product, cons)
        rising = set(niche.index[niche.label == "rising"])
        last = self.posts[self.posts.creator_id == cid].tail(20)
        return sorted(rising & set(" ".join(last.hashtags).split()))[:4]

    def explain(self, product, t, cid, cons=None):
        """(reasons for, what could prove it wrong), both from this creator's own numbers."""
        r = t.loc[cid]
        change = r.views50 / max(r.views_usual, 1) - 1
        why = [f"Expected {int(r.views50):,} views per post (range {int(r.views10):,} to {int(r.views90):,}), {change:+.0%} against "
               "their recent typical post; this forecast is for a sponsored post, which usually does worse than an ordinary one",
               f"Expected engagement rate {(r.likes50 + r.comments50) / max(r.views50, 1):.1%} (likes and comments per view)",
               f"Brand-fit factor {r.fit:.2f} of 1, from the words in recent titles and tags",
               f"About {rupees(r.price / max(r.views50, 1) * 1000)} per 1,000 expected views at the simulated price"]
        tags = self.rising_tags(product, cid, cons)
        if tags:
            why.append("Uses rising tags: " + ", ".join(tags))
        if r.emerging:
            why.append("Emerging: recent views are up at least 15%")
        recent = self.posts[self.posts.creator_id == cid].tail(20).views
        wrong = [f"A post lands near the low end: {int(r.views10):,} views, {1 - r.views10 / max(r.views50, 1):.0%} below expected",
                 f"The real price differs from the simulated {rupees(r.price)}"]
        if len(recent) >= 20 and recent.tail(10).median() < 0.85 * recent.head(10).median():
            wrong.append(f"Views are falling: the last 10 posts have a median {1 - recent.tail(10).median() / recent.head(10).median():.0%} "
                         "below the 10 before")
        if r.fit < 0.75:
            wrong.append("Their content matches the product only weakly")
        if r.trend > 1.02:
            wrong.append("The rising tags they use stop rising before the campaign runs")
        if r.n < 30:
            wrong.append(f"Only {int(r.n)} posts of history")
        if r.risk != "low":
            wrong.append("Manual review finds the flagged pattern is not genuine audience behaviour")
        wrong.append("Their audience is not the target audience (no audience data to check)")
        return why, wrong

    def row(self, product, t, cid, posts, cons=None, rank=None):
        r = t.loc[cid]
        why, wrong = self.explain(product, t, cid, cons)
        return dict(id=int(cid), alias=r.alias, category=r.category, followers=int(r.followers), posts=int(posts),
                    price=int(r.price), spend=int(posts * r.price), risk=r.risk, flags=r["flags"], unsafe=r.unsafe,
                    fit=round(float(r.fit), 2), why=why, wrong=wrong, rank=rank,
                    engagement_rate=round(float((r.likes50 + r.comments50) / max(r.views50, 1)), 4),
                    **{k: [int(r[f"{k}10"]), int(r[f"{k}50"]), int(r[f"{k}90"])] for k in ("views", "likes", "comments")})

    @staticmethod
    def ranking(t, c):
        """Rank of every eligible creator by the value of one post (performance, brand fit, trend and risk)."""
        _, s = optimiser._eligible(t, {**c, "excluded": []})
        return {} if s is None else {i: n + 1 for n, i in enumerate(s.sort_values(ascending=False).index)}

    def excluded_because(self, product, t, cid, cons, base=None):
        """Plain reasons a creator is not in the plan."""
        c, r = {**optimiser.DEFAULTS, **cons}, t.loc[cid]
        if cid in c["excluded"]:
            return "You removed this creator."
        if c["categories"] and r.category not in c["categories"]:
            return f"Category '{r.category}' is outside this campaign ({', '.join(c['categories'])})."
        if len(r.unsafe) and not c["allow_unsafe"]:
            return f"Held back for brand safety: recent posts repeatedly mention {', '.join(r.unsafe)}."
        if r.risk == "high" and c["avoid_high"]:
            return "High authenticity risk: held for manual review. " + " ".join(f"{f}." for f in r["flags"])
        if c["low_risk_only"] and r.risk != "low":
            return f"This version allows low-risk creators only; this one is {r.risk}."
        if r.price > c["max_share"] * c["budget"]:
            return (f"One post ({rupees(r.price)}) is above the cap of {c['max_share']:.0%} of budget per creator. "
                    f"It fits from a budget of {rupees(np.ceil(r.price / c['max_share']))}.")
        base, forced = base or optimiser.solve(t, c), optimiser.solve(t, {**c, "pinned": c["pinned"] + [cid]})
        if not base["ok"] or not forced["ok"]:
            return "No plan including this creator satisfies every limit."
        change = forced["score"] / base["score"] - 1
        facts = f"(expected {int(r.views50):,} views per post at {rupees(r.price)}, risk {r.risk}, brand fit {r.fit:.2f})"
        if change > -0.003:
            return f"Adding this creator gives a plan of about equal value; the optimiser stops within 0.3% of the best {facts}."
        out = sorted(set(base["posts"]) - set(forced["posts"]))
        lost = f" It would push out {', '.join(t.alias[i] for i in out[:3])}." if out else ""
        return f"Others give more predicted value for the money: forcing this creator in lowers plan value by {-change:.1%} {facts}.{lost}"

    def budget_reason(self, product, t, cid, cons, posts):
        """Why this creator got this many posts: the first limit another post would break, from the plan's own numbers."""
        c = {**optimiser.DEFAULTS, **cons}
        r, n = t.loc[cid], posts[cid]
        spend = sum(t.price[i] * k for i, k in posts.items())
        spare = c["budget"] * (1 - c["reserve"]) - spend
        in_cat = sum(t.price[i] * k for i, k in posts.items() if t.category[i] == r.category)
        s = optimiser.score(t, c)
        per = s / t.price
        top = max(posts, key=lambda i: t.price[i] * posts[i])
        head = f"{t.alias[cid]} gets {rupees(n * r.price)}: {n} post(s) at {rupees(r.price)} each."
        if n >= c["max_posts"]:
            why = f"They are at the limit of {c['max_posts']} posts per creator, so a small total only means a low price per post."
        elif (n + 1) * r.price > c["max_share"] * c["budget"]:
            why = f"Another post would break the cap of {c['max_share']:.0%} of budget for one creator ({rupees(c['max_share'] * c['budget'])})."
        elif r.price > spare:
            why = f"Another post costs {rupees(r.price)}, but only {rupees(spare)} is unspent outside the {c['reserve']:.0%} reserve."
        elif len(c["categories"] or []) != 1 and in_cat + r.price > c["category_share"] * c["budget"]:
            why = f"Another post would break the cap of {c['category_share']:.0%} of budget for {r.category}."
        else:
            why = f"A repeat post counts {c['decay']:.0%} as much as the one before, so the money is worth more elsewhere."
        parts = [head, why]
        if top != cid:
            parts.append(f"For comparison, {t.alias[top]} gets the most ({rupees(posts[top] * t.price[top])}); this creator gives "
                         f"{per[cid] / per[top]:.1f} times their value per rupee.")
        if r.risk in ("medium", "uncertain"):
            weight = (optimiser.STRICT if c["authentic_first"] else optimiser.RISK)[r.risk]
            parts.append(f"Their value is reduced to {weight:.0%} because risk is {r.risk}" + (": " + "; ".join(r["flags"]) if r["flags"] else "") + ".")
        return " ".join(parts)

    def plan(self, product, constraints):
        t = self.table(product, constraints)
        res = optimiser.solve(t, constraints)
        if not res["ok"]:
            return res
        c = res["constraints"]
        ranks = self.ranking(t, c)
        rows = sorted((self.row(product, t, cid, k, c, ranks.get(cid)) for cid, k in res["posts"].items()), key=lambda x: -x["spend"])
        # What was given up: the strongest eligible creators left out.
        pool = t[~t.index.isin(list(res["posts"]) + c["excluded"])]
        if c["categories"]:
            pool = pool[pool.category.isin(c["categories"])]
        if c["low_risk_only"]:
            pool = pool[pool.risk == "low"]
        if not c["allow_unsafe"]:
            pool = pool[pool.unsafe.str.len() == 0]
        left = optimiser.score(t, c).reindex(pool.index)
        sacrificed = []
        affordable = left[pool.price <= c["max_share"] * c["budget"]]  # real alternatives, not just unaffordable ones
        for cid in list(affordable.nlargest(3).index) + list(pool.views50[pool.risk == "high"].nlargest(1).index):
            r = pool.loc[cid]
            sacrificed.append({"alias": r.alias, "id": int(cid), "why": self.excluded_because(product, t, cid, c, res)})
        niche = self.campaign_trends(product, c)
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
        rising = list(order.index[order.label == "rising"])
        words = [w for w in self.campaign(product, c)[1].split() if len(w) >= 3]
        related = [tag for tag in rising if any(w in tag or tag in w for w in words)]
        momentum = self.category_momentum()
        categories = [dict(name=k, views_change=round(float(momentum.get(k, 0)), 3), creators=sum(r["category"] == k for r in rows),
                           spend=sum(r["spend"] for r in rows if r["category"] == k)) for k in c["categories"] or []]
        return dict(ok=True, rows=rows, spend=int(res["spend"]), budget=c["budget"], reserve=int(c["budget"] - res["spend"]),
                    totals=optimiser.simulate(t, res["posts"]), sacrificed=sacrificed, constraints=c, agents=agents,
                    themes=[f"#{tag}" for tag in related[:4]], other_rising=[f"#{tag}" for tag in rising if tag not in related][:4],
                    category_facts=categories, categories=c["categories"], unavailable=[{"what": a, "why": b} for a, b in UNAVAILABLE],
                    trends=[dict(tag=tag, **{k: v for k, v in r.items() if k != "rank"}) for tag, r in keep.to_dict("index").items()],
                    source=self.source, data_end=str(self.posts.published_at.max().date()))

    def scenarios(self, product, constraints):
        """Different choices for the same campaign, and the follower-count strategy at the same budget for reference."""
        t = self.table(product, constraints)
        base = {**optimiser.DEFAULTS, **constraints}
        d = optimiser.DEFAULTS
        usual = {"low_risk_only": False, "min_creators": d["min_creators"], "max_share": d["max_share"], "decay": d["decay"]}
        options = {"Balanced": {**usual, "engagement": 0.5},
                   "Engagement first": {**usual, "engagement": 1.0, "decay": 1.0},
                   "Lower risk": {**usual, "engagement": 0.5, "low_risk_only": True},
                   "Reach first": {**usual, "engagement": 0.0, "decay": 1.0},
                   "Spread wider": {**usual, "engagement": 0.5, "min_creators": 8, "max_share": 0.15}}
        out, seen = [], {}
        for name, change in options.items():
            res = optimiser.solve(t, {**base, **change})
            if res["ok"]:
                key = tuple(sorted(res["posts"].items()))
                out.append({**self._summary(name, t, res["posts"], base), "changes": change, "same_as": seen.get(key)})
                seen.setdefault(key, name)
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
        t = self.table(product, c)
        ranks = self.ranking(t, c)
        if c["categories"]:
            t = t[t.category.isin(c["categories"])]
        return [dict(id=int(i), alias=r.alias, category=r.category, followers=int(r.followers), price=int(r.price),
                     views=[int(r.views10), int(r.views50), int(r.views90)], likes=int(r.likes50), risk=r.risk,
                     fit=round(float(r.fit), 2), posts=chosen.get(int(i), 0), pinned=int(i) in c["pinned"],
                     excluded=int(i) in c["excluded"], rank=ranks.get(i), unsafe=r.unsafe,
                     engagement_rate=round(float((r.likes50 + r.comments50) / max(r.views50, 1)), 4)) for i, r in t.iterrows()]

    def detail(self, product, cid, constraints=None):
        t = self.table(product, constraints)
        r = t.loc[cid]
        hist = self.posts[self.posts.creator_id == cid].tail(30)
        growth = self.growth[self.growth.creator_id == cid].tail(52)
        why, wrong = self.explain(product, t, cid, constraints)
        return dict(ok=True, id=int(cid), alias=r.alias, category=r.category, risk=r.risk, flags=r["flags"],
                    checklist=audit.checklist(r), unsafe=r.unsafe, why=why, wrong=wrong,
                    history=[{"date": str(d.date()), "views": int(v), "likes": int(l)} for d, v, l in zip(hist.published_at, hist.views, hist.likes)],
                    followers=[{"week": str(w.date()), "followers": int(f)} for w, f in zip(growth.week, growth.followers)],
                    predicted={k: [int(r[f"{k}10"]), int(r[f"{k}50"]), int(r[f"{k}90"])] for k in ("views", "likes", "comments")})

def code_stamp():
    """Changes whenever the code behind a saved model, forecast or result changes, so none of them goes stale."""
    here = Path(__file__).parent
    names = ("data.py", "model.py", "audit.py", "trends.py", "optimiser.py", "evaluate.py", "core.py", "brief.py")
    return hashlib.sha256(b"".join((here / n).read_bytes().replace(b"\r\n", b"\n") for n in names)).hexdigest()[:16]

def load_planner(path=data.DATA):
    """Everything needed on a fresh copy: generate the data, train and evaluate, then load."""
    from . import evaluate  # evaluate imports this module
    data.ensure(path)
    model_file = path / "model.joblib"
    saved = joblib.load(model_file) if model_file.exists() else None  # written by sir.evaluate on this machine
    if not saved or saved["source"] != data.source(path) or saved.get("code") != code_stamp() or not (path / "metrics.json").exists():
        print("Training models and evaluating them (about a minute, first run only)...", flush=True)
        evaluate.run(path)
        saved = joblib.load(model_file)
    planner = Planner(path=path, models=saved["models"])
    planner.warm(path / "trends.joblib")
    return planner
