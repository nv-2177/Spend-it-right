"""Evaluation on the newest 15% of posts, which training and calibration never see."""
import json
import numpy as np, pandas as pd
import joblib
from . import data, model, optimiser, trends, llm, brief
from .audit import audit
from .core import Planner, MODELS

def accuracy(table, models):
    t3 = model.cutoffs(table)[2]
    test = table[(table.published_at > t3) & (table.n_prior >= 5)]
    pred = model.predict(models, test)
    out = {"test_from": str(t3.date())}
    for name, (raw, base) in model.TARGETS.items():
        d = test.dropna(subset=[raw, base])
        z = pred[name][test.index.get_indexer(d.index)]
        y = d[raw]
        mean20 = np.log1p(table.groupby("creator_id")[name].transform(
            lambda s: s.astype(float).shift().rolling(20, min_periods=3).mean())).reindex(d.index)
        mae = lambda x: float(np.nanmean(np.abs(y - x)))
        value = d[name].to_numpy(float)
        out[name] = dict(test_posts=len(d), mae_model=mae(np.log1p(z[:, 1])), mae_recent_mean=mae(mean20), mae_recent_median=mae(d[base]),
                         coverage_80=float(np.mean((value >= np.floor(z[:, 0])) & (value <= np.ceil(z[:, 2])))),
                         median_abs_pct_error=float(np.median(np.abs(z[:, 1] - value) / np.maximum(value, 1))))
    return out

def llm_baseline(table, models, n=100, batch=20):
    """Ask Gemini to predict views from the last 10 views; compare on the same posts."""
    if not llm.available():
        return {"status": "not run: GEMINI_API_KEY was not set"}
    t3 = model.cutoffs(table)[2]
    test = table[(table.published_at > t3) & (table.n_prior >= 10)].sample(n, random_state=0)
    got = []
    for start in range(0, n, batch):
        part = test.iloc[start:start + batch]
        items = [table[(table.creator_id == r.creator_id) & (table.index < i)].views.tail(10).astype(int).tolist() for i, r in part.iterrows()]
        ans = llm.ask_json("For each creator you get view counts of their last 10 videos, oldest first. Predict the next video's "
                           "views. Reply as a JSON array of integers in the same order.\n" + json.dumps(items), timeout=90)
        if not isinstance(ans, list) or len(ans) != len(part):
            return {"status": "failed: the model reply was not usable"}
        got += ans
    z = model.predict(models, test)["views"][:, 1]
    y = np.log1p(test.views.to_numpy(float))
    return {"status": "run", "model": llm.MODEL, "posts": n, "mae_llm": float(np.mean(np.abs(y - np.log1p(np.maximum(got, 0))))),
            "mae_model": float(np.mean(np.abs(y - np.log1p(z))))}

def portfolio(models, seeds=(1, 2, 3, 4, 5), budgets=(3e5, 6e5, 1e6, 2e6), products=("sunscreen", "phone", "snack")):
    """Choose using only the past, then score each choice with the actual next posts of the chosen creators."""
    c, p, g = data.load()
    start = model.cutoffs(p)[2]
    future = p[p.published_at >= start]
    actual = {k: {cid: x[k].fillna(0).to_numpy(float) for cid, x in future.groupby("creator_id")} for k in ("views", "likes", "comments")}
    base = Planner(as_of=start, models=models)
    rows = []
    for seed in seeds:
        prices = data.prices(base.creators, seed)
        for product in products:
            t = base.table(product).copy()
            t["price"] = prices.reindex(t.index)
            pool = t[t.category.isin(brief.PRODUCTS[product][0])]
            rng = np.random.default_rng(seed)
            for b in budgets:
                cons = {**optimiser.DEFAULTS, "budget": b, "categories": brief.PRODUCTS[product][0]}
                res = optimiser.solve(t, cons)
                if not res["ok"]:
                    continue
                plans = {"ours": res["posts"],
                         "most_followed": optimiser.greedy(t, pool.followers.sort_values(ascending=False).index, cons),
                         "recent_views": optimiser.greedy(t, pool.views.sort_values(ascending=False).index, cons),
                         "random": optimiser.greedy(t, rng.permutation(pool.index), cons)}
                for name, plan in plans.items():
                    spend = sum(t.price[i] * n for i, n in plan.items())
                    total = {k: sum(actual[k].get(i, np.zeros(0))[:n].sum() for i, n in plan.items()) for k in actual}
                    rows.append(dict(run=(seed, product, b), strategy=name, spend=spend,
                                     views=total["views"], engagement=total["likes"] + 5 * total["comments"]))
    d = pd.DataFrame(rows)
    out = {"runs": int(d.run.nunique())}
    for metric in ("views", "engagement"):
        # Per rupee actually spent, so a strategy is not rewarded or punished for leftover budget.
        d["per"] = d[metric] / d.spend.clip(lower=1)
        w = d.pivot(index="run", columns="strategy", values="per")
        out[metric] = {k: dict(median_lift=float((w.ours / w[k].clip(lower=1e-9) - 1).median()), win_rate=float((w.ours > w[k]).mean()))
                       for k in ("most_followed", "recent_views", "random")}
    return out

def injection_check(c, p, g, share=0.02, factor=12, seed=0):
    """Inflate the followers of a few real creators and count how many the auditor then flags."""
    rng = np.random.default_rng(seed)
    base = audit(c, p, g)
    pick = rng.choice(base.index, int(len(base) * share), replace=False)
    c2 = c.copy()
    c2.loc[c2.creator_id.isin(pick), "followers"] *= factor
    after = audit(c2, p, g)
    hit = lambda a: a.loc[pick].risk.isin(["high", "medium"]).mean()
    return dict(injected=len(pick), follower_multiplier=factor, flagged_before=float(hit(base)), flagged_after=float(hit(after)),
                share_of_all_creators_flagged=float(base.risk.isin(["high", "medium"]).mean()))

def main():
    c, p, g = data.load()
    table = model.features(c, p, g)
    models = model.fit(table)
    MODELS.parent.mkdir(exist_ok=True)
    joblib.dump({"models": models, "features": model.FEATURES, "source": data.source()}, MODELS)
    share = trends.weekly_share(p)
    report = dict(source=data.source(), accuracy=accuracy(table, models), llm_baseline=llm_baseline(table, models),
                  portfolio=portfolio(models), trends=trends.backtest(share), anomaly_injection=injection_check(c, p, g))
    (data.ROOT / "metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
