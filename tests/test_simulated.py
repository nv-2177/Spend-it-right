"""The app runs on generated data only, from a fresh copy of the repository."""
import os, shutil, subprocess, sys
from pathlib import Path
import pandas as pd
from sir import data

ROOT = Path(__file__).resolve().parents[1]

def tracked():
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True)
    return [f for f in out.stdout.splitlines() if (ROOT / f).is_file()]

def test_same_seed_same_data(tmp_path):
    for name in ("a", "b"):
        data.generate(40, out=tmp_path / name)
    for f in ("creators.csv", "posts.csv", "growth.csv", "comments.csv"):
        assert (tmp_path / "a" / f).read_bytes() == (tmp_path / "b" / f).read_bytes()

def test_what_is_generated(tmp_path):
    data.generate(out=tmp_path)
    c, p, g = data.load(tmp_path)
    assert c.category.nunique() >= 8 and c.followers.min() < 10_000 and c.followers.max() > 500_000 and (c.price > 0).all()
    assert {"views", "likes", "comments", "hashtags", "published_at"} <= set(p.columns)
    kinds = set(c.suspicious.dropna()) - {""}
    assert kinds == {"bought_followers", "follower_jump", "bought_engagement", "bot_comments"}
    assert len(pd.read_csv(tmp_path / "comments.csv"))

def test_no_real_data_loader_or_result_remains():
    words = ("youniverse", "zenodo", "sir.fetch", "sir.convert", "kaggle", "youtube (")
    here = Path(__file__).name
    for f in tracked():
        if f.endswith((".py", ".jsx", ".js", ".md", ".json", ".txt", ".html", "ignore", "Dockerfile")) and here not in f and "lock" not in f:
            text = (ROOT / f).read_text(encoding="utf8").lower()
            assert not [w for w in words if w in text], f
    assert not (ROOT / "metrics.json").exists() and not (ROOT / "models").exists()

def test_a_fresh_clone_runs_without_data_or_network(tmp_path):
    for f in tracked():
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / f, tmp_path / f)
    assert not (tmp_path / "data").exists()
    code = """
import socket
def refuse(self, address):
    if address[0] not in ("127.0.0.1", "::1"):
        raise OSError("network is off in this test: " + str(address))
    return real(self, address)
real, socket.socket.connect = socket.socket.connect, refuse
from fastapi.testclient import TestClient
from sir.server import make_app
client = TestClient(make_app())
r = client.post("/api/plan", json={"brief": "sunscreen launch, budget ₹10,00,000"}).json()
assert r["ok"], r
m = client.get("/api/info").json()["metrics"]
assert m["accuracy"]["views"]["test_posts"] > 0 and m["source"]["name"] == "Simulated data"
"""
    env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "PYTHONPATH")}
    done = subprocess.run([sys.executable, "-W", "ignore", "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=900)
    assert done.returncode == 0, done.stdout + done.stderr
    assert (tmp_path / "data" / "posts.csv").exists() and (tmp_path / "data" / "model.joblib").exists()
