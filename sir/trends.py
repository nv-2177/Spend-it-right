"""Trend Scout. Weekly share of active creators using a tag, forecast with ARIMA and backtested."""
import warnings
import numpy as np, pandas as pd
from statsmodels.tsa.arima.model import ARIMA

HORIZON, WEEKS = 8, 104
GENERIC = {"youtube", "youtuber", "video", "videos", "new", "vlog", "vlogs", "vlogger", "funny", "live", "channel", "subscribe"}

def weekly_share(posts, min_creators=15):
    """DataFrame week x tag. Only tags used by enough different creators, so one channel cannot make a trend."""
    end = posts.published_at.max()
    w = posts[posts.published_at > end - pd.Timedelta(weeks=WEEKS)]
    w = w.assign(week=(end - w.published_at).dt.days // 7)
    e = w[["creator_id", "week", "hashtags"]].assign(tag=w.hashtags.str.split()).explode("tag").dropna(subset=["tag"])
    u = e.drop_duplicates(["creator_id", "week", "tag"])
    wide = u.groupby("tag").creator_id.nunique()
    active = w.groupby("week").creator_id.nunique()
    # Tags on almost everything ("video", "youtube") say nothing about a campaign.
    common = 0.15 * w.creator_id.nunique() if len(wide) > 200 else np.inf  # small vocabularies keep every tag
    keep = wide[(wide >= min_creators) & (wide <= common)].index.difference(GENERIC)
    m = u[u.tag.isin(keep)].groupby(["week", "tag"]).size().unstack(fill_value=0)
    m = m.reindex(range(WEEKS - 1, -1, -1), fill_value=0)
    return m.div(active.reindex(m.index).clip(lower=1), axis=0).fillna(0)

def arima(series):
    """(forecast, lower, upper) for the next HORIZON weeks; 80% interval."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ARIMA(np.sqrt(series), order=(1, 1, 1)).fit()
        f = fit.get_forecast(HORIZON)
        ci = f.conf_int(alpha=0.2)
    return tuple(np.clip(x, 0, None) ** 2 for x in (f.predicted_mean, ci[:, 0], ci[:, 1]))

def backtest(share, top=60):
    """Forecast the last HORIZON weeks from earlier weeks; compare with two simple baselines."""
    tags = share.mean().sort_values(ascending=False).index[:top]
    err = {"arima": [], "last_week": [], "mean_8_weeks": []}
    inside = []
    for t in tags:
        train, test = share[t].to_numpy()[:-HORIZON], share[t].to_numpy()[-HORIZON:]
        f, lo, hi = arima(train)
        err["arima"].append(np.abs(f - test).mean())
        err["last_week"].append(np.abs(train[-1] - test).mean())
        err["mean_8_weeks"].append(np.abs(train[-8:].mean() - test).mean())
        inside.append(np.mean((test >= lo - 1e-9) & (test <= hi + 1e-9)))
    return {"tags": len(tags), "horizon_weeks": HORIZON, "mae": {k: float(np.mean(v)) for k, v in err.items()},
            "coverage_80": float(np.mean(inside))}

def forecast(share, tags=None, top=80):
    """One row per tag: recent share, forecast share, expected change, label and confidence."""
    if tags is None:
        tags = share.mean().sort_values(ascending=False).index[:top]
    rows = []
    median_share = share.mean().median()
    for t in tags:
        s = share[t].to_numpy()
        f, lo, hi = arima(s)
        now, nxt = s[-8:].mean(), f.mean()
        change = nxt / max(now, 1e-4) - 1
        year = s[-52:].mean()
        width = (hi - lo).mean() / max(nxt, 1e-4)
        # The label also needs the recent past to agree, so noise alone does not make a trend.
        past = s[-8:].mean() / max(s[-16:-8].mean(), 1e-4) - 1
        label = ("rising" if past > 0.15 and change > -0.05 else "declining" if past < -0.15 and change < 0.05
                 else "saturated" if year > 3 * median_share and abs(past) <= 0.15 else "stable")
        rows.append(dict(tag=t, share_now=float(now), share_next=float(nxt), change=float(change), recent_change=float(past),
                         label=label, confidence="high" if width < 0.8 else "medium" if width < 1.6 else "low",
                         history=[round(float(v), 5) for v in s[-26:]], forecast=[round(float(v), 5) for v in f],
                         low=[round(float(v), 5) for v in lo], high=[round(float(v), 5) for v in hi]))
    cols = ["tag", "share_now", "share_next", "change", "recent_change", "label", "confidence", "history", "forecast", "low", "high"]
    return pd.DataFrame(rows, columns=cols).set_index("tag")

def creator_factor(posts, table):
    """1.2 if all of a creator's recent posts use rising tags, 0.8 if all use declining ones."""
    rising, falling = set(table.index[table.label == "rising"]), set(table.index[table.label == "declining"])
    last = posts.groupby("creator_id").tail(20)
    tags = last.hashtags.str.split().map(set)
    s = tags.map(lambda x: bool(x & rising)).astype(float) - tags.map(lambda x: bool(x & falling)).astype(float)
    return 1 + 0.2 * s.groupby(last.creator_id).mean()
