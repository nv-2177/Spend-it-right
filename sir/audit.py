"""Campaign Auditor. Flags are reasons for a person to review a creator, never proof of fraud."""
import re
import numpy as np, pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.feature_extraction.text import TfidfVectorizer

UNSAFE = {"gambling": r"gambling|betting|casino|poker", "tobacco or vaping": r"\bvap(?:e|es|ing)\b|cigarette|\bsmoking\b",
          "alcohol": r"liquor|whisk(?:e)?y|vodka|\bbeer\b|\bdrunk\b", "adult content": r"\bnsfw\b|porn|onlyfans|\bnude",
          "weapons": r"\bguns?\b|firearm|ammunition", "drugs": r"\bweed\b|marijuana|cannabis"}

def audit(creators, posts, growth=None, as_of=None, comments=None):
    """One row per creator: detection measures, flags in plain words and a risk level."""
    last = posts.groupby("creator_id").tail(30).copy()
    last["com"] = last.comments.astype(float)
    last["lpv"] = last.likes / last.views.clip(lower=1)
    last["cpl"] = last.com / last.likes.clip(lower=1)
    last["ll"] = np.log1p(last.likes)
    g = last.groupby("creator_id")
    a = pd.DataFrame({
        "n": posts.groupby("creator_id").size(),
        "views": g.views.median(), "likes": g.likes.median(), "comments": g.com.median(),
        "like_rate": g.lpv.median(), "comment_ratio": g.cpl.median(), "spread": g.ll.std(),
        "uniformity": g.lpv.std() / g.lpv.mean().clip(lower=1e-6),
    }).join(creators.set_index("creator_id")[["followers", "category"]])
    centre = g.ll.median()
    mad = (last.ll - last.creator_id.map(centre)).abs().groupby(last.creator_id).median().clip(lower=0.05)
    high = last.ll - last.creator_id.map(centre) > 3.5 * 1.4826 * last.creator_id.map(mad)
    a["spikes"] = high.groupby(last.creator_id).sum()
    a["view_rate"] = a.views / a.followers
    a["jump"] = 0.0
    if growth is not None:
        h = growth if as_of is None else growth[growth.week < as_of]
        h = h[h.week >= h.week.max() - pd.Timedelta(weeks=52)].sort_values(["creator_id", "week"])
        d = np.log(h.followers.clip(lower=1)).groupby(h.creator_id).diff()
        top, typical = d.groupby(h.creator_id).max(), d.groupby(h.creator_id).median()
        # A jump counts only if it is both large and far above the creator's own normal week.
        a["jump"] = top.where((top > np.log(1.25)) & (top > 8 * typical.clip(lower=0.002)), 0).reindex(a.index).fillna(0)

    a["repeated"], a["generic"] = np.nan, np.nan
    if comments is not None:
        for cid, group in comments[comments.creator_id.isin(a.index)].groupby("creator_id"):
            found = check_comments(group.text.astype(str).tolist())
            if "repeated" in found:
                a.loc[cid, ["repeated", "generic"]] = found["repeated"], found["generic"]

    tier = pd.cut(a.followers, [0, 1e4, 1e5, 5e5, np.inf], labels=False)
    peer = [tier, a.category]
    def below(col, q):
        return a[col] < a.groupby(peer)[col].transform(lambda s: s.quantile(q))
    def above(col, q):
        return a[col] > a.groupby(peer)[col].transform(lambda s: s.quantile(q))
    checks = {
        "low_views": (below("view_rate", 0.05), "Typical views are {view_rate:.1%} of followers, in the bottom 5% of similar creators"),
        "low_likes": (below("like_rate", 0.025), "Likes are {like_rate:.2%} of views, unusually low for similar creators"),
        "high_likes": (above("like_rate", 0.975), "Likes are {like_rate:.2%} of views, unusually high for similar creators"),
        "comment_ratio": (below("comment_ratio", 0.025) | above("comment_ratio", 0.975),
                          "Comments per like ({comment_ratio:.2f}) is unusual for similar creators"),
        "jump": (a.jump > 0, "Followers rose sharply in a single week during the past year"),
        "spikes": (a.spikes >= 4, "{spikes:.0f} of the last 30 posts spike far above the creator's normal likes"),
        "comments": (a.generic >= 0.4, "{generic:.0%} of sampled comments are generic and {repeated:.0%} are repeated"),
        "uniform": (a.uniformity < a.uniformity.quantile(0.02), "Like rate is unusually identical from post to post"),
    }
    x = np.column_stack([np.log(a.view_rate + 1e-6), np.log(a.like_rate + 1e-6), np.log(a.comment_ratio.fillna(a.comment_ratio.median()) + 1e-6),
                         a.spread.fillna(0), a.jump])
    x = (x - x.mean(0)) / (x.std(0) + 1e-9)
    iforest = IsolationForest(random_state=0, contamination=0.08).fit_predict(x) == -1
    lof = LocalOutlierFactor(n_neighbors=min(30, len(a) - 1), contamination=0.08).fit_predict(x) == -1
    a["anomaly_votes"] = iforest.astype(int) + lof.astype(int)

    flags = [[] for _ in range(len(a))]
    codes = [[] for _ in range(len(a))]
    records = a.to_dict("records")
    for code, (mask, text) in checks.items():
        for i in np.flatnonzero(mask.to_numpy()):
            flags[i].append(text.format(**records[i]))
            codes[i].append(code)
    a["flags"], a["codes"] = flags, codes
    count = a["flags"].str.len()
    a["risk"] = np.where((count >= 2) & (a.anomaly_votes >= 1), "high", np.where(count >= 1, "medium", "low"))
    a.loc[a.n < 30, "risk"] = "uncertain"
    return a

def checklist(r):
    """The six detection parameters for one creator, each with a status a manager can read."""
    hit = set(r["codes"])
    def row(name, value, *codes):
        return {"parameter": name, "value": value, "status": "review" if hit & set(codes) else "no concern seen"}
    out = [
        row("Engagement rate", f"views {r.view_rate:.1%} of followers; likes {r.like_rate:.2%} of views", "low_views", "low_likes", "high_likes"),
        row("Follower growth", "sharp one-week rise" if r.jump > 0 else "no sharp rise in the past year", "jump"),
        row("Like-to-comment ratio", "comment counts not available" if pd.isna(r.comment_ratio) else f"{r.comment_ratio:.2f} comments per like", "comment_ratio"),
        row("Comment authenticity", "no comment sample" if pd.isna(r.generic) else f"{r.generic:.0%} generic, {r.repeated:.0%} repeated in the sample", "comments"),
        row("Engagement consistency", f"{r.spikes:.0f} spike posts in the last 30", "spikes"),
        row("Engagement patterns", f"like-rate variation {r.uniformity:.2f}", "uniform"),
    ]
    if pd.isna(r.comment_ratio):
        out[2]["status"] = "not assessed"
    if pd.isna(r.generic):
        out[3]["status"] = "not assessed"
    return out

GENERIC = re.compile(r"^(?:nice|great|good|awesome|amazing|super|cool|wow|love(?: it| this)?|first|beautiful|best|"
                     r"nice (?:video|post|pic)|great (?:video|post|content)|check (?:out )?my (?:channel|page|profile).*|"
                     r"follow (?:me|back).*|sub(?:scribe)? (?:to )?(?:me|my).*)$")

def check_comments(comments):
    """Repetition and generic-text measures for a sample of comments."""
    norm = [" ".join(re.findall(r"[a-z0-9]+", c.lower())) for c in comments if c.strip()]
    n = len(norm)
    if n < 10:
        return {"status": "uncertain", "n": n, "why": "At least 10 comments are needed."}
    s = pd.Series(norm)
    repeated = float(s[s != ""].duplicated(keep=False).sum() / n)
    generic = float(sum(bool(GENERIC.match(c)) for c in norm) / n)
    empty = float((s == "").mean())  # only emoji or punctuation, or non-Latin text
    score = max(repeated, generic)
    return {"status": "review" if score >= 0.4 else "no concern seen", "n": n, "repeated": repeated, "generic": generic,
            "no_latin_words": empty, "why": "A pattern to look at, not proof that accounts are fake."}

class BrandIndex:
    """Text index of every creator's recent titles and tags. Built once, queried per campaign."""
    def __init__(self, posts):
        recent = posts.groupby("creator_id").tail(30)
        docs = (recent.caption + " " + recent.hashtags).groupby(recent.creator_id).agg(" ".join).str.lower()
        self.ids = docs.index
        self.vectors = TfidfVectorizer(stop_words="english", sublinear_tf=True, min_df=2 if len(docs) > 50 else 1)
        self.matrix = self.vectors.fit_transform(docs)
        # A topic is listed when it recurs, so one passing mention does not count.
        hits = {k: (docs.str.count(rx) >= 3).to_numpy() for k, rx in UNSAFE.items()}
        self.unsafe = pd.Series([[k for k in UNSAFE if hits[k][i]] for i in range(len(docs))], index=docs.index)

    def fit(self, query):
        """Brand-fit factor from 0.5 (no match) to 1, per creator."""
        sim = pd.Series((self.matrix @ self.vectors.transform([query]).T).toarray().ravel(), index=self.ids)
        return (0.5 + 0.5 * sim.rank(pct=True)).where(sim > 0, 0.5)

def emerging(creators, posts):
    f = creators.set_index("creator_id").followers
    last = posts.groupby("creator_id").tail(30)
    pos = last.groupby("creator_id").cumcount(ascending=False)
    new, old = last[pos < 10].groupby("creator_id").views.median(), last[pos >= 10].groupby("creator_id").views.median()
    size = last.groupby("creator_id").size()
    new, old = new.reindex(size.index), old.reindex(size.index)  # short histories have no "old" part
    return (new >= 1.15 * old) & (size >= 30) & (f.reindex(size.index) < 1e5)
