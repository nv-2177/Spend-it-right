"""XGBoost quantile models for views, likes and comments, relative to the creator's recent level.

Intervals are widened by split-conformal calibration on a later slice of time.
"""
import numpy as np, pandas as pd
import xgboost as xgb

CATS = ["beauty", "fashion", "fitness", "food", "travel", "tech", "gaming", "education", "music", "entertainment"]
TARGETS = {"views": ("lv", "views_med20"), "likes": ("ll", "med20"), "comments": ("lc", "com_med20")}
FEATURES = ["med5", "med20", "std20", "slope", "views_med5", "views_med20", "views_std20", "com_med20",
            "gap", "n_prior", "log_followers", "followers_growth", "views_per_follower",
            "category", "month", "dow", "n_tags", "sponsored"]
QS = (0.1, 0.5, 0.9)

def features(creators, posts, growth):
    """Every history feature is shifted by one post; followers are the last record before the post date."""
    p = posts.merge(creators[["creator_id", "category", "followers"]], on="creator_id")
    f = growth.rename(columns={"week": "published_at", "followers": "f_now"}).sort_values("published_at")
    p = p.sort_values("published_at")
    p = pd.merge_asof(p, f, on="published_at", by="creator_id", allow_exact_matches=False)
    p = pd.merge_asof(p, f.assign(published_at=f.published_at + pd.Timedelta(weeks=8)).rename(columns={"f_now": "f_old"}),
                      on="published_at", by="creator_id", allow_exact_matches=False)
    p = p.sort_values(["creator_id", "published_at", "post_id"]).reset_index(drop=True)
    p["lv"], p["ll"], p["lc"] = np.log1p(p.views), np.log1p(p.likes), np.log1p(p.comments.astype(float))
    g = p.groupby("creator_id")
    def roll(col, n, how):
        r = g[col].shift().groupby(p.creator_id).rolling(n, min_periods=3)
        return getattr(r, how)().reset_index(level=0, drop=True)
    p["med5"], p["med20"], p["std20"] = roll("ll", 5, "median"), roll("ll", 20, "median"), roll("ll", 20, "std")
    p["views_med5"], p["views_med20"], p["views_std20"] = roll("lv", 5, "median"), roll("lv", 20, "median"), roll("lv", 20, "std")
    p["com_med20"] = roll("lc", 20, "median")
    p["slope"] = p.views_med5 - p.views_med20
    p["gap"] = g.published_at.diff().dt.total_seconds() / 86400
    p["n_prior"] = g.cumcount()
    now = p.f_now.fillna(p.followers).clip(lower=1)
    p["log_followers"] = np.log(now)
    p["followers_growth"] = np.log(now / p.f_old.clip(lower=1))
    p["views_per_follower"] = p.views_med20 - p.log_followers
    p["category"] = p.category.map({c: i for i, c in enumerate(CATS)}).fillna(-1)
    p["month"], p["dow"] = p.published_at.dt.month, p.published_at.dt.day_of_week
    p["n_tags"] = p.hashtags.str.split().str.len()
    return p

def cutoffs(posts):
    return posts.published_at.quantile([0.60, 0.75, 0.85]).tolist()

def fit(table):
    """Train on the oldest 60%, calibrate on 75-85%. The newest 15% is never touched here."""
    t1, t2, t3 = cutoffs(table)
    d = table[table.n_prior >= 5]
    tr = d[d.published_at <= t1]
    cal = d[(d.published_at > t2) & (d.published_at <= t3)]
    models = {}
    for target, (raw, base) in TARGETS.items():
        a = tr.dropna(subset=[raw, base])
        m = xgb.XGBRegressor(objective="reg:quantileerror", quantile_alpha=np.array(QS), n_estimators=250,
                             learning_rate=0.05, max_depth=5, min_child_weight=40, subsample=0.8, random_state=0)
        m.fit(a[FEATURES], a[raw] - a[base])
        b = cal.dropna(subset=[raw, base])
        z, y = m.predict(b[FEATURES]), (b[raw] - b[base]).to_numpy()
        models[target] = (m, float(np.quantile(np.maximum(z[:, 0] - y, y - z[:, 2]), 0.8)), base)
    return models

def predict(models, rows):
    """{target: array (rows, 3)} of low, median, high."""
    out = {}
    for target, (m, q, base) in models.items():
        z = m.predict(rows[FEATURES])
        z[:, 0] -= q
        z[:, 2] += q
        z = np.sort(z, axis=1) + rows[base].fillna(0).to_numpy()[:, None]
        out[target] = np.clip(np.expm1(z), 0, None)
    return out

def upcoming(creators, posts, growth, as_of):
    """One hypothetical sponsored post per creator, dated as_of."""
    as_of = pd.Timestamp(as_of).normalize()
    hist = posts[posts.published_at < as_of]
    nxt = pd.DataFrame({"creator_id": hist.creator_id.unique()})
    typical = hist.groupby("creator_id").tail(20)
    nxt["hashtags"] = nxt.creator_id.map(typical.hashtags.str.split().str.len().groupby(typical.creator_id).median()
                                         ).fillna(0).astype(int).map(lambda n: " ".join("t" * n))
    nxt["published_at"], nxt["post_id"], nxt["sponsored"] = as_of, 10**12, 1
    nxt["views"], nxt["likes"], nxt["comments"], nxt["caption"] = 0, 0, 0, ""
    t = features(creators, pd.concat([hist, nxt], ignore_index=True), growth[growth.week < as_of])
    t = t[(t.post_id == 10**12) & (t.n_prior >= 3)]
    return t.set_index("creator_id", drop=False)
