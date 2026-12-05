"""Archive NOAA CPC 6-10 day, 8-14 day and week 3-4 outlooks, read at each Maine station.

CPC publishes each outlook as KMZ polygons ("45% chance of above normal temperature", ...)
at https://ftp.cpc.ncep.noaa.gov/GIS/us_tempprcpfcst/. This finds the polygon that covers each
station and saves data/archive/cpc/<product>/<issued>.json. A point outside every polygon is
"equal chances" (EC: 33/33/33). One record per issue date; re-running is a no-op.

    python3 fetch/cpc.py
"""

from __future__ import annotations

import hashlib
import io
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime

from common import ARCHIVE, fetch, load_points, utc_now, write_json

BASE = "https://ftp.cpc.ncep.noaa.gov/GIS/us_tempprcpfcst"
PRODUCTS = {
    "610temp": "6-10 day temperature", "610prcp": "6-10 day precipitation",
    "814temp": "8-14 day temperature", "814prcp": "8-14 day precipitation",
    "wk34temp": "week 3-4 temperature", "wk34prcp": "week 3-4 precipitation",
}
NS = {"k": "http://www.opengis.net/kml/2.2"}
HEADER = re.compile(r"Created:\s*(\d+/\d+/\d{4}).*Valid:\s*(\d+/\d+/\d{4})\s*-\s*(\d+/\d+/\d{4})")


def mdy(s: str) -> str:
    return datetime.strptime(s, "%m/%d/%Y").date().isoformat()


def ring(el) -> list[tuple[float, float]]:
    pts = []
    for tok in el.findtext("k:coordinates", "", NS).split():
        lon, lat, *_ = tok.split(",")
        pts.append((float(lon), float(lat)))
    return pts


def inside(lon: float, lat: float, poly: list[tuple[float, float]]) -> bool:
    """Even-odd ray casting."""
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def field(desc: str, label: str) -> str | None:
    m = re.search(rf"<td>{label}</td>\s*<td>([^<]*)</td>", desc)
    return m.group(1).strip() if m else None


def parse(kml: bytes) -> tuple[dict, list[dict]]:
    root = ET.fromstring(kml)
    name = root.findtext("k:Document/k:name", "", NS)
    m = HEADER.search(name)
    if not m:
        raise ValueError(f"unrecognised outlook header: {name!r}")
    head = {"title": name, "issued": mdy(m[1]), "valid_start": mdy(m[2]), "valid_end": mdy(m[3])}
    areas = []
    for pm in root.iter(f"{{{NS['k']}}}Placemark"):
        desc = pm.findtext("k:description", "", NS)
        cat, prob = field(desc, "Category"), field(desc, "Probability")
        polys = []
        for pg in pm.iter(f"{{{NS['k']}}}Polygon"):
            outer = ring(pg.find("k:outerBoundaryIs/k:LinearRing", NS))
            holes = [ring(r) for r in pg.findall("k:innerBoundaryIs/k:LinearRing", NS)]
            polys.append((outer, holes))
        areas.append({"category": cat, "probability": float(prob) if prob else None,
                      "label": pm.findtext("k:name", "", NS), "polys": polys})
    return head, areas


def classify(lon: float, lat: float, areas: list[dict]) -> dict:
    hits = [a for a in areas if any(inside(lon, lat, o) and not any(inside(lon, lat, h) for h in hs)
                                    for o, hs in a["polys"])]
    if not hits:
        return {"category": "EC", "probability": 33.3, "label": "Equal chances"}
    # Shouldn't overlap; if they do, keep the strongest signal and say so.
    best = max(hits, key=lambda a: a["probability"] or 0)
    out = {k: best[k] for k in ("category", "probability", "label")}
    if len(hits) > 1:
        out["overlapping_areas"] = len(hits)
    return out


def run(product: str, now) -> str:
    url = f"{BASE}/{product}_latest.kmz"
    body = fetch("cpc", url, f"{product}_latest.kmz", now)
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        kml = z.read(next(n for n in z.namelist() if n.endswith(".kml")))
    head, areas = parse(kml)
    out = ARCHIVE / "cpc" / product / f"{head['issued']}.json"
    if out.exists():
        return f"{product}: issued {head['issued']} already archived"
    stations = {p["id"]: classify(p["lon"], p["lat"], areas) for p in load_points(include_private=False)}
    write_json(out, {
        "source": "NOAA Climate Prediction Center", "official": True,
        "product": product, "description": PRODUCTS[product], **head,
        "fetched_at": now.isoformat(),
        "url": url, "dated_url": f"{BASE}/{product}_{head['issued'].replace('-', '')}.kmz",
        "sha256": hashlib.sha256(body).hexdigest(),
        "note": "Category is the favoured tercile vs 1991-2020 normals; probability is CPC's chance of it. EC = equal chances.",
        "stations": stations,
    })
    summary = ", ".join(f"{k} {v['category']} {v['probability']:.0f}%" for k, v in stations.items())
    return f"{product} ({head['valid_start']}..{head['valid_end']}): {summary}"


def main() -> int:
    now = utc_now()
    failed = 0
    for product in PRODUCTS:
        try:
            print(run(product, now))
        except Exception as e:
            failed += 1
            print(f"{product}: FAILED {e}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
