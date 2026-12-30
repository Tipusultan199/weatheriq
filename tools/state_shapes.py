"""US state outlines for the PDF reports, from the us-atlas package (ISC license, based on US Census Bureau shapes).

python tools/state_shapes.py frontend/node_modules/us-atlas/states-albers-10m.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from weatheriq import geo  # noqa: E402


def main(source: str) -> None:
    topo = json.loads(Path(source).read_text(encoding="utf-8"))
    (sx, sy), (tx, ty) = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        line = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            line.append((x * sx + tx, y * sy + ty))
        arcs.append(line)
    codes = {r["fips"]: r["state"] for r in geo.STATES}
    shapes = {}
    for g in topo["objects"]["states"]["geometries"]:
        if g["id"] not in codes:
            continue
        rings = [ring for polygon in (g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]) for ring in polygon]
        out = []
        for ring in rings:
            points: list[tuple[float, float]] = []
            for i in ring:
                line = arcs[i] if i >= 0 else arcs[~i][::-1]
                points += line[1:] if points else line
            kept = [points[0]]
            for p in points[1:]:
                if abs(p[0] - kept[-1][0]) + abs(p[1] - kept[-1][1]) >= 1.2:
                    kept.append(p)
            if len(kept) > 3:
                out.append([round(v, 1) for p in kept for v in p])
        shapes[codes[g["id"]]] = out
    target = ROOT / "backend/weatheriq/exports/us_states.json"
    target.write_text(
        json.dumps(
            {
                "source": "us-atlas 3 (ISC license), US Census Bureau cartographic boundaries, Albers projection",
                "width": 975,
                "height": 610,
                "states": dict(sorted(shapes.items())),
            },
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    print(f"{len(shapes)} states, {target.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1])
