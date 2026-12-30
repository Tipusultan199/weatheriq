"""Browser tests: they use the running application the way a manager would.

Without WEATHERIQ_URL a server is started on a free port. Every test fails if the page logs an error or a warning, a request
fails or a script stops, unless the test says that it expects this.

    python -m pytest tests/e2e
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

import pytest

sync = pytest.importorskip("playwright.sync_api", reason="needs: pip install -e .[dev] and playwright install chromium")

READY = "!document.querySelector('[role=status]:not(p)') && !document.querySelector('[aria-busy=true]')"
CELLS = "t => [...t.tBodies[0].rows].map(r => [...r.cells].map(c => c.innerText.trim()))"
SIZES = {"desktop": {"width": 1440, "height": 900}, "phone": {"width": 390, "height": 844}}


@pytest.fixture(scope="session")
def url():
    given = os.environ.get("WEATHERIQ_URL")
    if given:
        yield given.rstrip("/")
        return
    if not (Path(__file__).parents[2] / "frontend" / "dist" / "index.html").is_file():
        pytest.skip("The web app is not built yet. Run: npm ci && npm run build (in frontend/)")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-m", "weatheriq", "serve"], env=os.environ | {"PORT": str(port)})
    address, ready = f"http://127.0.0.1:{port}", False
    for _ in range(120):
        try:
            ready = urllib.request.urlopen(f"{address}/api/health", timeout=20).status == 200
            break
        except OSError:
            if server.poll() is not None:
                break
            time.sleep(0.5)
    if not ready:
        server.kill()
        if os.environ.get("WEATHERIQ_REQUIRE_DB") == "1":
            raise RuntimeError("The web server did not start.")
        pytest.skip("The web server did not start; PostgreSQL is probably not running.")
    yield address
    server.terminate()
    server.wait(10)


@pytest.fixture(scope="session")
def browser():
    with sync.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


class App:
    """One browser page, with short names for what the tests do often."""

    def __init__(self, page, url: str):
        self.page, self.url, self.problems = page, url, []
        page.set_default_timeout(15_000)
        page.on(
            "console", lambda m: self.problems.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None
        )
        page.on("pageerror", lambda e: self.problems.append(f"script error: {e}"))
        page.on("requestfailed", lambda r: self.problems.append(f"failed request: {r.url} {r.failure}"))
        page.on("response", lambda r: self.problems.append(f"status {r.status}: {r.url}") if r.status >= 400 else None)

    def open(self, path: str = "/"):
        self.page.goto(self.url + path)
        self.ready()
        return self.page

    def ready(self) -> None:
        """The last click has been handled and all data has arrived."""
        self.page.evaluate(
            "new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(done, 50))))"
        )
        self.page.wait_for_load_state("networkidle")
        self.page.wait_for_function(READY, timeout=60_000)

    def arrive(self, title: str) -> None:
        """Another page has opened after a click on a link."""
        self.page.get_by_role("heading", level=1, name=title, exact=True).wait_for()
        self.ready()

    def api(self, path: str, method: str = "GET", body: dict | None = None, **params):
        r = self.page.request.fetch(f"{self.url}/api/{path}", method=method, params=params, data=body)
        assert r.ok, f"{method} {path} {params}: {r.status} {r.text()[:300]}"
        return r.json()

    def kpi(self, label: str) -> str:
        return self.page.locator(f'[data-kpi="{label}"] > div').nth(1).inner_text().strip()

    def table(self, name: str):
        return self.page.locator(f'table[aria-label="{name}"]')

    def rows(self, name: str) -> list[list[str]]:
        return self.table(name).evaluate(CELLS)

    def chart(self, title: str):
        return self.page.locator(f'[data-chart][aria-label^="{title}: chart"]')

    def gone(self, locator) -> None:
        locator.first.wait_for(state="detached")

    def card(self, title: str):
        return self.page.locator("section", has=self.page.get_by_role("heading", name=title, exact=True)).last

    def tab(self, name: str) -> None:
        self.page.get_by_role("tab", name=name).click()

    def choose(self, group: str, option: str) -> None:
        self.page.get_by_role("group", name=group, exact=True).get_by_role("button", name=option, exact=True).click()

    def filter(self, label: str, value: str) -> None:
        self.page.get_by_role("group", name="Filters").get_by_label(label, exact=True).select_option(value)
        self.ready()

    def slide(self, label: str, value: float) -> None:
        self.page.get_by_role("slider", name=label, exact=True).fill(f"{value:g}")

    def save(self, button) -> tuple[str, bytes]:
        """Clicks a download button and returns the name and the content of the file."""
        with self.page.expect_download(timeout=120_000) as d:
            button.click()
        return d.value.suggested_filename, Path(d.value.path()).read_bytes()

    @contextmanager
    def expecting(self, *words: str):
        """Problems with one of these words are part of the test; at least one must appear."""
        before = len(self.problems)
        yield
        new = self.problems[before:]
        assert any(w in p for p in new for w in words), f"expected {words}, got {new}"
        self.problems[before:] = [p for p in new if not any(w in p for w in words)]


@pytest.fixture
def make(browser, url):
    """Opens pages with other sizes or settings; checks all of them for problems at the end."""
    contexts, apps = [], []

    def build(size: str = "desktop", dark: bool = False) -> App:
        context = browser.new_context(
            viewport=SIZES[size], accept_downloads=True, reduced_motion="reduce", has_touch=size == "phone"
        )
        if dark:
            context.add_init_script("localStorage.setItem('theme', 'dark')")
        contexts.append(context)
        apps.append(App(context.new_page(), url))
        return apps[-1]

    yield build
    problems = [p for a in apps for p in a.problems]
    for c in contexts:
        c.close()
    assert not problems, "\n".join(problems)


@pytest.fixture
def app(make) -> App:
    return make()
