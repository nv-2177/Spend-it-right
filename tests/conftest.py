"""Shared fixtures: made-up data, and a real server plus Microsoft Edge for the interface tests."""
import socket, threading, time
import pytest
from sir import data
from sir.core import Planner
from sir.server import make_app

@pytest.fixture(scope="session")
def planner(tmp_path_factory):
    path = tmp_path_factory.mktemp("data")
    data.make_synthetic(150, out=path)
    return Planner(path=path)

@pytest.fixture(scope="session")
def base_url(planner, tmp_path_factory):
    import uvicorn
    if not (data.ROOT / "web" / "dist" / "index.html").exists():
        pytest.skip("build the web app first: cd web && npm run build")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    app = make_app(planner, db=tmp_path_factory.mktemp("db") / "plans.db")
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True

@pytest.fixture(scope="session")
def browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as pw:
        try:
            b = pw.chromium.launch(channel="msedge")
        except sync.Error:
            pytest.skip("Microsoft Edge is not available")
        yield b
        b.close()

@pytest.fixture
def page(browser, base_url):
    pg = browser.new_page(viewport={"width": 1280, "height": 900})
    pg.set_default_timeout(20_000)
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.goto(base_url)
    yield pg
    assert not pg.errors
    pg.close()
