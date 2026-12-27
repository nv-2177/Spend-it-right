"""All data in this app is SIMULATED and generated here from a fixed seed. No files or network are needed.

generate() writes four CSVs: creators, posts, weekly follower counts and a sample of comments.
"""
import json, shutil
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
VERSION = 1          # raise when the generator changes, so old data and results are rebuilt
SEED = 2027
N_CREATORS = 640
START, END = pd.Timestamp("2025-01-01"), pd.Timestamp("2026-12-19")
FILES = ("creators.csv", "posts.csv", "growth.csv", "comments.csv")

# Per category: tags that rise over time, tags that fade, steady tags, and words used in captions.
NICHES = {
    "beauty": (["sunscreen", "spf", "skinbarrier"], ["contour", "mattelip", "glitter"], ["skincare", "makeup", "routine", "serum", "glow", "acne"],
               ["sunscreen", "spf", "skincare", "skin", "serum", "moisturizer", "makeup", "lipstick", "glow", "routine", "beach", "sun"]),
    "fashion": (["thrift", "campuslook", "summerfit"], ["skinnyjeans", "logomania", "fastfashion"], ["ootd", "style", "sneakers", "lookbook", "haul", "denim"],
                ["outfit", "fashion", "style", "sneakers", "shoes", "clothing", "lookbook", "haul", "summer", "streetwear"]),
    "fitness": (["running", "mobility", "outdoorworkout"], ["detox", "crashdiet", "waisttrainer"], ["gym", "protein", "yoga", "workout", "strength", "cardio"],
                ["workout", "gym", "protein", "nutrition", "running", "outdoor", "sun", "fitness", "shoes", "snack"]),
    "food": (["hostelfood", "millets", "airfryer"], ["charcoal", "freakshake", "cloudbread"], ["recipe", "cafe", "streetfood", "baking", "snack", "breakfast"],
             ["recipe", "snack", "taste", "cafe", "college", "food", "cooking", "protein"]),
    "travel": (["solotravel", "workation", "hills"], ["bucketlist", "cruise", "resortlife"], ["trek", "beach", "roadtrip", "backpacking", "summer", "budgettrip"],
               ["travel", "beach", "trek", "backpack", "luggage", "trip", "summer", "outdoor", "sun", "packing"]),
    "tech": (["budgetphone", "studyapps", "aitools"], ["tablet", "smartwatch", "nft"], ["smartphone", "laptop", "gadget", "review", "unboxing", "android"],
             ["smartphone", "phone", "camera", "laptop", "unboxing", "review", "android", "app", "study", "performance"]),
    "gaming": (["mobilegaming", "esports", "indiegames"], ["lootbox", "battlepass", "speedrun"], ["gameplay", "walkthrough", "stream", "gamer", "console", "pcbuild"],
               ["game", "gameplay", "phone", "laptop", "snack", "stream", "review", "performance"]),
    "education": (["examprep", "studywithme", "notetaking"], ["ranktips", "cramming", "flashcards"], ["study", "college", "career", "maths", "science", "language"],
                  ["study", "college", "exam", "laptop", "app", "productivity", "notes", "student"]),
}
CATS = list(NICHES)
KINDS = ("bought_followers", "follower_jump", "bought_engagement", "bot_comments")
OPENERS = ["Honestly", "Okay", "Wait", "So", "Finally", "Lately", "Today", "For me", "As a student", "Not gonna lie", "Quick note", "Last week"]
MIDDLES = ["the part about {} helped me", "your take on {} is useful", "I tried the {} idea", "can you cover {} next", "my {} questions got answered",
           "the {} comparison was fair", "I disagree a little about {}", "that {} tip saved money", "the {} section ran long", "please show more {}"]
ENDINGS = ["a lot", "this time", "for sure", "if possible", "again", "more than I expected", "with my friends", "before exams", "on a budget", "soon", "", ""]
BOT_LINES = ["nice", "great video", "awesome", "love it", "nice post", "amazing", "check my channel", "follow me back", "wow", "super"]

def generate(n_creators=N_CREATORS, seed=SEED, out=DATA):
    rng = np.random.default_rng(seed)
    out.mkdir(parents=True, exist_ok=True)
    days = (END - START).days
    weeks = pd.date_range(START - pd.Timedelta(weeks=8), END, freq="W")
    n_bad = max(len(KINDS), int(n_creators * 0.08))
    kind = dict(zip(rng.choice(n_creators, n_bad, replace=False).tolist(), [KINDS[i % len(KINDS)] for i in range(n_bad)]))
    creators, posts, growth, comments = [], [], [], []
    for i in range(n_creators):
        cat = CATS[i % len(CATS)]
        rising, fading, steady, words = NICHES[cat]
        tags = rising + fading + steady
        bad = kind.get(i, "")
        real = 10 ** rng.uniform(3.45, 5.95)  # the audience that actually watches
        reach = np.clip(rng.lognormal(np.log(0.25), 0.45) * (real / 1e4) ** -0.12, 0.04, 0.9)
        like_rate, comment_rate = rng.lognormal(np.log(0.045), 0.3), rng.lognormal(np.log(0.025), 0.3)
        momentum = rng.normal(0, 0.3)          # change in views per year
        short = rng.random() < 0.05            # too little history to judge
        n = int(rng.integers(8, 25)) if short else int(rng.integers(35, 130))
        when = np.sort(rng.integers(days - 120 if short else 0, days + 1, n))
        unsafe = rng.random() < 0.02
        drift = 0.0
        for d in when:
            date = START + pd.Timedelta(days=int(d))
            age = d / days
            w = np.array([0.25 + 2.5 * age] * 3 + [2.2 - 2.0 * age] * 3 + [1.0] * 6)
            chosen = list(rng.choice(tags, size=int(rng.integers(2, 5)), replace=False, p=w / w.sum()))
            sponsored = int(rng.random() < 0.12)
            drift = 0.6 * drift + rng.normal(0, 0.18)
            mu = (np.log(real * reach) + momentum * (age - 0.5) * 2 + drift + (0.2 if set(chosen) & set(rising) else 0)
                  - 0.2 * sponsored + 0.08 * np.cos(2 * np.pi * (date.month - 5) / 12))
            views = max(20, int(np.exp(mu + rng.normal(0, 0.3))))
            lr = like_rate * rng.lognormal(0, 0.2)
            likes = int(views * lr)
            com = int(likes * comment_rate * rng.lognormal(0, 0.25))
            if bad == "bought_engagement":
                likes, com = int(views * like_rate * 5 * rng.lognormal(0, 0.02)), int(likes * 0.002)
            w1, w2 = rng.choice(words, size=2, replace=False)
            caption = f"My {w1} and {w2} notes" + (" with betting tips and casino picks" if unsafe and rng.random() < 0.3 else "")
            posts.append((len(posts), i, date, caption, " ".join(chosen), sponsored, views, likes, com))

        shown = int(real * (12 if bad == "bought_followers" else 1))
        level = shown * 0.8 * np.exp(np.cumsum(rng.normal(0.002, 0.004, len(weeks))))
        level *= shown / level[-1]
        if bad == "follower_jump":
            at = int(rng.integers(len(weeks) - 40, len(weeks) - 4))
            level[:at] /= rng.uniform(1.8, 2.8)
        growth += [(i, week, max(100, int(v))) for week, v in zip(weeks, level)]
        for _ in range(30):
            if bad == "bot_comments" and rng.random() < 0.8:
                comments.append((i, str(rng.choice(BOT_LINES))))
            elif rng.random() < 0.08:
                comments.append((i, str(rng.choice(BOT_LINES))))
            else:
                topic = str(rng.choice(words))
                comments.append((i, f"{rng.choice(OPENERS)} {str(rng.choice(MIDDLES)).format(topic)} {rng.choice(ENDINGS)}".strip()))
        creators.append((i, f"Creator {i + 1:04d}", cat, max(100, int(level[-1])), bad))

    c = pd.DataFrame(creators, columns=["creator_id", "alias", "category", "followers", "suspicious"])
    c.insert(4, "price", prices(c, seed).to_numpy().astype(int))
    c.to_csv(out / "creators.csv", index=False)
    pd.DataFrame(posts, columns=["post_id", "creator_id", "published_at", "caption", "hashtags", "sponsored", "views", "likes", "comments"]
                 ).to_csv(out / "posts.csv", index=False)
    pd.DataFrame(growth, columns=["creator_id", "week", "followers"]).to_csv(out / "growth.csv", index=False)
    pd.DataFrame(comments, columns=["creator_id", "text"]).to_csv(out / "comments.csv", index=False)
    (out / "SOURCE.json").write_text(json.dumps({"name": "Simulated data", "generator": VERSION, "seed": seed,
                                                 "creators": len(c), "posts": len(posts), "until": str(END.date())}), encoding="utf8")

def ensure(path=DATA):
    """Generate the data on first run, or again if the generator changed. Old results are removed with it."""
    current = source(path)
    if current.get("generator") == VERSION and all((path / f).exists() for f in FILES):
        return False
    for f in ("plans.db", "model.joblib", "metrics.json", "trends.joblib", "raw"):
        old = path / f
        shutil.rmtree(old) if old.is_dir() else old.unlink(missing_ok=True)
    print("Generating simulated data...", flush=True)
    generate(out=path)
    return True

def load(path=DATA):
    c = pd.read_csv(path / "creators.csv", keep_default_na=False)
    p = pd.read_csv(path / "posts.csv", parse_dates=["published_at"]).fillna({"caption": "", "hashtags": ""})
    p = p.sort_values(["creator_id", "published_at", "post_id"]).reset_index(drop=True)
    g = pd.read_csv(path / "growth.csv", parse_dates=["week"]).sort_values(["week", "creator_id"]).reset_index(drop=True)
    return c, p, g

def comments(path=DATA):
    f = path / "comments.csv"
    return pd.read_csv(f) if f.exists() else pd.DataFrame(columns=["creator_id", "text"])

def source(path=DATA):
    f = path / "SOURCE.json"
    return json.loads(f.read_text(encoding="utf8")) if f.exists() else {}

def followers_at(creators, growth, as_of):
    """Followers as last recorded before as_of; creators without a record keep the value in creators.csv."""
    last = growth[growth.week < as_of].groupby("creator_id").followers.last()
    return creators.assign(followers=creators.creator_id.map(last).fillna(creators.followers).clip(lower=1).astype(int))

def prices(creators, seed=SEED, scale=1.0):
    """Simulated price per post in rupees, by follower band. Independent of any model."""
    bands = [(1e4, 5e3, 1e4), (1e5, 1e4, 5e4), (5e5, 5e4, 2e5), (1e6, 2e5, 4e5), (np.inf, 4e5, 8e5)]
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
