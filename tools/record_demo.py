"""Fills the static demo with answers of the running application. The demo needs no server, so it can be put on any website.

    VITE_DEMO=1 npm --prefix frontend run build        writes frontend/dist-demo
    python -m weatheriq serve                          in a second window
    python tools/record_demo.py                        writes frontend/dist-demo/demo and frontend/dist-demo/files

Recorded are all periods without a filter, every single filter for the last 12 months, all products, the customers of the
customer page, and the answers to the suggested questions. `frontend/src/lib/demo.ts` reads these files.
`.github/workflows/demo.yml` does all this after a change and publishes the result.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "frontend" / "dist-demo"
FILTERED = ("overview", "sales", "products", "profitability", "customers")
FIXED = (
    "meta",
    "pricing",
    "market",
    "forecast",
    "marketing",
    "commercialization",
    "product-data",
    "status",
    "assistant",
)


def main(url: str) -> None:
    def ask(path: str, body: dict | None = None, **params) -> bytes:
        query = f"?{urllib.parse.urlencode(params)}" if params else ""
        data = json.dumps(body).encode() if body else None
        request = urllib.request.Request(f"{url}/api/{path}{query}", data, {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=120) as answer:
            return answer.read()

    def write(name: str, content: bytes | dict | list) -> None:
        raw = (
            content
            if isinstance(content, bytes)
            else json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode()
        )
        (DEMO / "demo" / f"{name}.json").write_bytes(raw)

    if not (DEMO / "index.html").is_file():
        sys.exit("Build the demo pages first: VITE_DEMO=1 npm --prefix frontend run build")
    for folder in ("demo", "files"):
        (DEMO / folder).mkdir(exist_ok=True)
        for old in (DEMO / folder).iterdir():
            old.unlink()
    slug = lambda s: re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    meta = json.loads(ask("meta"))
    for page in FIXED:
        write(page, ask(page))
    last = next(p for p in meta["periods"] if p["id"] == "last_12")
    single = [
        (k, v)
        for k, values in (("family", meta["families"]), ("region", meta["regions"]), ("channel", meta["channels"]))
        for v in values
    ]
    for page in FILTERED:
        for p in meta["periods"]:
            write(f"{page}_{p['start']}_{p['end']}", ask(page, start=p["start"], end=p["end"]))
        for key, value in single:
            write(
                f"{page}_{last['start']}_{last['end']}_{slug(value)}",
                ask(page, start=last["start"], end=last["end"], **{key: value}),
            )
    write("product", {s["sku_code"]: json.loads(ask(f"products/{s['sku_code']}")) for s in meta["skus"]})
    listed = json.loads(ask("customers", start=last["start"], end=last["end"]))["customers"]
    write("customer", {str(c["customer_id"]): json.loads(ask(f"customers/{c['customer_id']}")) for c in listed})
    questions = json.loads(ask("assistant"))["suggestions"]
    write("answers", {q: json.loads(ask("assistant", {"question": q})) for q in questions})
    files = json.loads(ask("deliverables"))
    (DEMO / "files" / "index.json").write_text(json.dumps(files), encoding="utf-8")
    for f in files:
        (DEMO / "files" / f["name"]).write_bytes(ask(f"deliverables/{f['name']}"))
    shutil.copy(ROOT / "docs" / "social-preview.png", DEMO / "preview.png")
    everything = [f for f in DEMO.rglob("*") if f.is_file()]
    print(f"{len(everything)} files, {sum(f.stat().st_size for f in everything) / 1e6:.1f} MB in {DEMO}")


if __name__ == "__main__":
    main((sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/"))
