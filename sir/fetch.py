"""Download the public YouNiverse files (Horta Ribeiro & West, 2021; CC BY 4.0) from Zenodo.

The video metadata file is 13.6 GB. It is grouped by channel, so a prefix holds whole channel
histories; only the first META_MB are fetched. Parts already on disk are not fetched again.
"""
import shutil, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
BASE = "https://zenodo.org/api/records/4650046/files/{}/content"
META_MB = 320
PART = 40 * 1024 * 1024

def _get(url, headers):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-client", **headers}), timeout=120)

def _part(url, start, end, path):
    want = end - start + 1
    for attempt in range(8):
        have = path.stat().st_size if path.exists() else 0
        if have >= want:
            return
        try:
            with _get(url, {"Range": f"bytes={start + have}-{end}"}) as r, path.open("ab") as f:
                if r.status != 206:
                    raise OSError("server ignored the range request")
                shutil.copyfileobj(r, f, 1 << 20)
        except OSError as e:
            print(f"retry {path.name}: {e}", flush=True)
            time.sleep(10 * (attempt + 1))
    if path.stat().st_size < want:
        raise OSError(f"could not fetch {path.name}")

def fetch(name, limit=None, workers=4):
    out = RAW / name
    if out.exists():
        return
    url = BASE.format(name)
    with _get(url, {"Range": "bytes=0-0"}) as r:
        size = int(r.headers["Content-Range"].split("/")[1])
    size = min(size, limit) if limit else size
    spans = [(a, min(a + PART, size) - 1) for a in range(0, size, PART)]
    parts = [RAW / f"{name}.part{i:03d}" for i in range(len(spans))]
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(lambda x: _part(url, x[0][0], x[0][1], x[1]), zip(spans, parts)))
    with (RAW / (name + ".tmp")).open("wb") as f:
        for p in parts:
            with p.open("rb") as src:
                shutil.copyfileobj(src, f, 1 << 20)
    (RAW / (name + ".tmp")).rename(out)
    for p in parts:
        p.unlink()
    print(f"done {name} ({size / 1e6:.0f} MB)", flush=True)

def main():
    RAW.mkdir(parents=True, exist_ok=True)
    fetch("df_channels_en.tsv.gz")
    fetch("yt_metadata_en.jsonl.gz", limit=META_MB * 1024 * 1024)
    fetch("df_timeseries_en.tsv.gz")
    fetch("num_comments.tsv.gz")

if __name__ == "__main__":
    sys.exit(main())
