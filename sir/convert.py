"""Turn the raw YouNiverse files (see sir.fetch) into data/creators.csv, posts.csv and growth.csv."""
import gzip, json, re, zlib
import numpy as np, pandas as pd
from .data import DATA
from .fetch import RAW

START, END = "2017-01-01", "2019-09-01"   # videos at least two months old when crawled (Oct-Nov 2019)
ACTIVE_SINCE = "2019-06-01"
MIN_POSTS, MAX_POSTS, MAX_CREATORS = 30, 200, 2500
NICHE = {
    "beauty": r"makeup|skin ?care|beauty|sunscreen|cosmetic|lipstick|foundation|serum|hair ?(?:care|style|tutorial)|nail art",
    "fashion": r"fashion|outfit|ootd|lookbook|thrift|clothing|try ?on|sneaker|streetwear",
    "fitness": r"workout|fitness|\bgym\b|yoga|bodybuilding|weight ?loss|exercise|protein|marathon|calisthenics",
    "food": r"recipe|cooking|baking|\bfood\b|mukbang|street ?food|kitchen|chef\b|dessert",
    "travel": r"travel|backpacking|road ?trip|\btrek|hiking|beach|tourism|camping",
    "tech": r"smartphone|iphone|android|laptop|gadget|unboxing|pc build|\bgpu\b|tech review|software",
}
SPONSORED = re.compile(r"#ad\b|#sponsored|sponsored by|this video is sponsored|paid partnership|thanks? (?:to )?[\w ]{2,30} for sponsoring", re.I)

def read_lines(path):
    """Lines of a gzip file that may be cut short (we download only a prefix)."""
    d, rest = zlib.decompressobj(31), b""
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            parts = (rest + d.decompress(chunk)).split(b"\n")
            rest = parts.pop()
            yield from parts

def channels_of(lines):
    cur, rows = None, []
    for line in lines:
        r = json.loads(line)
        if r["channel_id"] != cur:
            if cur:
                yield cur, rows
            cur, rows = r["channel_id"], []
        rows.append(r)
    # The last group may be incomplete, so it is dropped.

def slim(r):
    desc, title = r.get("description") or "", r.get("title") or ""
    return {"display_id": r["display_id"], "upload_date": r["upload_date"], "view_count": r["view_count"],
            "like_count": r["like_count"], "title": title, "tags": r.get("tags") or "", "description": desc[:200],
            "sponsored": int(bool(SPONSORED.search(desc + " " + title)))}

def niche_of(rows, youtube_category):
    text = [f"{r['title']} {r['tags']}".lower() for r in rows]
    share = {k: np.mean([bool(re.search(v, t)) for t in text]) for k, v in NICHE.items()}
    best = max(share, key=share.get)
    if share[best] >= 0.25:
        return best
    return {"Gaming": "gaming", "Education": "education", "Music": "music"}.get(youtube_category, "entertainment")

def tokens(tags):
    out = [re.sub(r"[^0-9a-z]+", "", t.lower()) for t in tags.split(",")]
    return " ".join(dict.fromkeys(t for t in out if 2 < len(t) <= 30))

def main():
    ch = pd.read_csv(RAW / "df_channels_en.tsv.gz", sep="\t").set_index("channel")
    picked = {}
    for cid, rows in channels_of(read_lines(RAW / "yt_metadata_en.jsonl.gz")):
        if cid not in ch.index:
            continue
        vids = [slim(r) for r in rows if START <= (r.get("upload_date") or "") < END
                and r.get("view_count") is not None and r.get("like_count") is not None]
        if len(vids) < MIN_POSTS or max(r["upload_date"] for r in vids) < ACTIVE_SINCE:
            continue
        vids.sort(key=lambda r: (r["upload_date"], r["display_id"]))
        picked[cid] = (niche_of(vids[-MAX_POSTS:], ch.category_cc.get(cid)), vids[-MAX_POSTS:])
    print(f"{len(picked)} channels have enough recent videos", flush=True)

    ts = []
    for chunk in pd.read_csv(RAW / "df_timeseries_en.tsv.gz", sep="\t", usecols=["channel", "datetime", "subs"], chunksize=500_000):
        ts.append(chunk[chunk.channel.isin(picked)])
    ts = pd.concat(ts)
    ts["week"] = pd.to_datetime(ts.datetime, format="mixed").dt.normalize()
    ts = ts[ts.week < END].dropna(subset=["subs"]).sort_values(["channel", "week"])
    latest = ts.groupby("channel").subs.last()
    # Influencer range only; channels without a follower history cannot be audited for growth.
    keep = [c for c in picked if c in latest.index and 1_000 <= latest[c] <= 2_000_000]
    rng = np.random.default_rng(0)
    niche = [c for c in keep if picked[c][0] in NICHE]
    other = [c for c in keep if picked[c][0] not in NICHE]
    rng.shuffle(other)
    keep = sorted((niche + other)[:MAX_CREATORS])
    print(f"{len(keep)} creators kept ({len(niche)} in a campaign niche)", flush=True)

    wanted = {r["display_id"] for c in keep for r in picked[c][1]}
    comments = {}
    with gzip.open(RAW / "num_comments.tsv.gz", "rt", encoding="utf8") as f:
        head = f.readline().rstrip("\n").split("\t")
        i_id, i_n = head.index("display_id"), head.index("num_comms")
        for line in f:
            x = line.rstrip("\n").split("\t")
            if x[i_id] in wanted:
                comments[x[i_id]] = int(float(x[i_n]))

    creators, posts = [], []
    ids = {c: i for i, c in enumerate(keep)}
    order = rng.permutation(len(keep))  # aliases carry no information about the channel
    for c in keep:
        cat, vids = picked[c]
        creators.append((ids[c], f"Creator {order[ids[c]] + 1:04d}", cat, int(latest[c])))
        for r in vids:
            desc, tags = r.get("description") or "", tokens(r.get("tags") or "")
            posts.append((len(posts), ids[c], r["upload_date"][:10], f"{r['title']} {desc[:200]}".replace("\n", " "),
                          " ".join(tags.split()[:15]), r["sponsored"],
                          int(r["view_count"]), int(r["like_count"]), comments.get(r["display_id"])))
    pd.DataFrame(creators, columns=["creator_id", "alias", "category", "followers"]).to_csv(DATA / "creators.csv", index=False)
    p = pd.DataFrame(posts, columns=["post_id", "creator_id", "published_at", "caption", "hashtags", "sponsored", "views", "likes", "comments"])
    p["comments"] = p.comments.astype("Int64")
    p.to_csv(DATA / "posts.csv", index=False)
    g = ts[ts.channel.isin(ids)]
    pd.DataFrame({"creator_id": g.channel.map(ids), "week": g.week, "followers": g.subs.astype(int)}).to_csv(DATA / "growth.csv", index=False)
    (DATA / "SOURCE.json").write_text(json.dumps({
        "synthetic": False, "name": "YouNiverse (English YouTube, CC BY 4.0)", "creators": len(creators), "posts": len(p),
        "window": [START, END], "comment_counts_missing": float(p.comments.isna().mean()),
        "sponsored_share": float(p.sponsored.mean())}, indent=2))
    print(f"{len(p):,} posts written; comment count missing for {p.comments.isna().mean():.1%}")

if __name__ == "__main__":
    main()
