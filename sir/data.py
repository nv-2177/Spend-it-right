"""Data layer. Three CSVs in data/: creators, posts, growth (weekly followers).

sir.convert writes them from real YouNiverse files. make_synthetic() writes MADE-UP data for tests.
"""
import json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CATS = {
    "beauty": ["sunscreen", "skincare", "spf", "makeup", "glow", "routine", "serum"],
    "fashion": ["outfit", "style", "thrift", "ootd", "sneakers", "campuslook"],
    "fitness": ["workout", "gym", "running", "yoga", "protein", "outdoor"],
    "food": ["recipe", "cafe", "streetfood", "hostelfood", "baking", "snack"],
    "travel": ["trek", "beach", "roadtrip", "backpacking", "summer", "hills"],
    "tech": ["phone", "laptop", "gadget", "gaming", "app", "study"],
}

def make_synthetic(n_creators=600, seed=7, out=DATA):
    rng = np.random.default_rng(seed)
    out.mkdir(exist_ok=True)
    creators, posts, growth = [], [], []
    start, end = pd.Timestamp("2024-01-01"), pd.Timestamp("2025-12-31")
    weeks = pd.date_range(start - pd.Timedelta(weeks=4), end, freq="W")
    for i in range(n_creators):
        cat = list(CATS)[i % len(CATS)]
        followers = int(10 ** rng.uniform(3.4, 6.2))
        base_rate = np.clip(rng.lognormal(np.log(0.04), 0.5) * (followers / 1e4) ** -0.15, 0.002, 0.2)
        fake = rng.random() < 0.06  # inflated followers, hidden from the model
        if fake:
            base_rate *= 0.08
        trend = rng.normal(0, 0.35)  # log change in engagement per year
        n = int(rng.integers(15, 130))
        days = np.sort(rng.integers(0, (end - start).days, n))
        drift = 0.0
        for d in days:
            date = start + pd.Timedelta(days=int(d), hours=int(rng.integers(7, 23)))
            drift = 0.75 * drift + rng.normal(0, 0.2)
            tags = list(rng.choice(CATS[cat], size=int(rng.integers(1, 5)), replace=False))
            sponsored = int(rng.random() < 0.12)
            hype = 0.25 * (d / 730) if "sunscreen" in tags or "outdoor" in tags else 0.0
            mu = np.log(followers * base_rate) + trend * d / 365 + drift + hype - 0.25 * sponsored
            likes = int(np.expm1(max(0, mu + rng.normal(0, 0.35))))
            comments = int(likes * (0.002 if fake else rng.lognormal(np.log(0.025), 0.35)))
            views = int(likes * rng.lognormal(np.log(25), 0.3))
            posts.append((len(posts), i, date, f"{cat} {' '.join(tags)}", " ".join(tags), sponsored, views, likes, comments))
        creators.append((i, f"Creator {i + 1:04d}", cat, followers, int(fake)))
        growth += [(i, w, int(followers * (0.8 + 0.2 * k / len(weeks)))) for k, w in enumerate(weeks)]
    pd.DataFrame(creators, columns=["creator_id", "alias", "category", "followers", "injected_fake"]).to_csv(out / "creators.csv", index=False)
    pd.DataFrame(posts, columns=["post_id", "creator_id", "published_at", "caption", "hashtags", "sponsored", "views", "likes", "comments"]).to_csv(out / "posts.csv", index=False)
    pd.DataFrame(growth, columns=["creator_id", "week", "followers"]).to_csv(out / "growth.csv", index=False)
    (out / "SOURCE.json").write_text(json.dumps({"synthetic": True, "name": "made-up test data", "seed": seed}))

def load(path=DATA):
    missing = [n for n in ("creators.csv", "posts.csv", "growth.csv") if not (path / n).exists()]
    if missing:
        raise SystemExit(f"Missing {', '.join(missing)} in {path}. Run: python -m sir.fetch, then python -m sir.convert")
    c = pd.read_csv(path / "creators.csv")
    p = pd.read_csv(path / "posts.csv", parse_dates=["published_at"]).fillna({"caption": "", "hashtags": ""})
    p = p.sort_values(["creator_id", "published_at", "post_id"]).reset_index(drop=True)
    g = pd.read_csv(path / "growth.csv", parse_dates=["week"]).sort_values(["week", "creator_id"]).reset_index(drop=True)
    return c, p, g

def source(path=DATA):
    f = path / "SOURCE.json"
    return {"synthetic": False, "name": "unlabelled data", **(json.loads(f.read_text()) if f.exists() else {})}

def followers_at(creators, growth, as_of):
    """Followers as last recorded before as_of; creators without a record keep the value in creators.csv."""
    last = growth[growth.week < as_of].groupby("creator_id").followers.last()
    return creators.assign(followers=creators.creator_id.map(last).fillna(creators.followers).clip(lower=1).astype(int))

def prices(creators, seed=1, scale=1.0):
    """SIMULATED price per post in rupees, by follower band. Independent of any model."""
    bands = [(1e4, 2e3, 8e3), (1e5, 8e3, 5e4), (5e5, 5e4, 2e5), (1e6, 2e5, 4e5), (np.inf, 4e5, 8e5)]
    rng = np.random.default_rng(seed)
    out = []
    for f, x in zip(creators.followers, rng.random(len(creators))):
        prev = 0
        for top, lo, hi in bands:
            if f < top:
                pos = 0.5 * x + 0.5 * min(1, (f - prev) / ((top if np.isfinite(top) else 3e6) - prev))
                out.append(round((lo + (hi - lo) * pos) * scale, -2))
                break
            prev = top
    return pd.Series(out, index=creators.creator_id)
