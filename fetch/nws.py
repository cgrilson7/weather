"""Archive official NWS point forecasts for each Maine station (api.weather.gov).

For each point it pulls the 7-day forecast text periods and the raw 2.5 km forecast grid
(temperature, snow, liquid precip, ice), and saves a compact, timestamped record to
data/archive/nws/<ID>/<stamp>.json. A new record is written only when NWS has issued a new
forecast, so running this often costs nothing in the archive.

    python3 fetch/nws.py            # all public stations (+ private points if configured)
    python3 fetch/nws.py KPWM KBGR  # just these
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timedelta

from common import (ARCHIVE, PRIVATE, RAW, fetch, load_points, parse_valid_time, stamp,
                    utc_now, write_json)

API = "https://api.weather.gov"
GEOJSON = "application/geo+json"
MM_PER_IN = 25.4

# Grid layers to keep, and how to convert them.
LAYERS = {
    "maxTemperature": ("max_temp_f", lambda c: c * 9 / 5 + 32),
    "minTemperature": ("min_temp_f", lambda c: c * 9 / 5 + 32),
    "snowfallAmount": ("snow_in", lambda mm: mm / MM_PER_IN),
    "quantitativePrecipitation": ("qpf_in", lambda mm: mm / MM_PER_IN),
    "iceAccumulation": ("ice_in", lambda mm: mm / MM_PER_IN),
}
EXPECTED_UNITS = {"maxTemperature": "wmoUnit:degC", "minTemperature": "wmoUnit:degC",
                  "snowfallAmount": "wmoUnit:mm", "quantitativePrecipitation": "wmoUnit:mm",
                  "iceAccumulation": "wmoUnit:mm"}
# NWS grids carry snow/QPF/ice only ~3 days out, so totals stop at 72 h.
WINDOWS_H = [(0, 24), (24, 48), (48, 72), (0, 72)]


def series(grid_props: dict) -> dict:
    out = {}
    for layer, (key, conv) in LAYERS.items():
        g = grid_props.get(layer) or {}
        if g.get("uom") != EXPECTED_UNITS[layer]:
            raise ValueError(f"{layer}: unexpected unit {g.get('uom')!r}")
        rows = []
        for v in g.get("values", []):
            if v["value"] is None:
                continue
            start, end = parse_valid_time(v["validTime"])
            rows.append([start.isoformat(), end.isoformat(), round(conv(v["value"]), 2)])
        out[key] = rows
    return out


def window_total(rows: list, t0: datetime, h0: int, h1: int) -> float:
    """Sum an accumulation series over [t0+h0, t0+h1), prorating intervals that straddle the edges."""
    a, b = t0 + timedelta(hours=h0), t0 + timedelta(hours=h1)
    total = 0.0
    for s, e, val in rows:
        s, e = datetime.fromisoformat(s), datetime.fromisoformat(e)
        overlap = (min(e, b) - max(s, a)).total_seconds()
        if overlap > 0:
            total += val * overlap / (e - s).total_seconds()
    return round(total, 2)


def last_record(folder):
    files = sorted(folder.glob("*.json"))
    return json.loads(files[-1].read_text()) if files else None


def run_point(p: dict, now: datetime) -> str:
    raw_root = PRIVATE / "raw" if p["private"] else RAW
    out_dir = (PRIVATE / "archive" if p["private"] else ARCHIVE) / "nws" / p["id"]
    hashes = {}

    def get(url, name):
        body = fetch("nws", url, f"{p['id']}_{name}.json", now, GEOJSON, raw_root)
        hashes[name] = hashlib.sha256(body).hexdigest()
        return json.loads(body)

    meta = get(f"{API}/points/{p['lat']:.4f},{p['lon']:.4f}", "points")["properties"]
    grid = get(meta["forecastGridData"], "grid")["properties"]
    fc = get(meta["forecast"], "forecast")["properties"]

    rec = {
        "source": "NWS api.weather.gov",
        "official": True,
        "point": {k: p[k] for k in ("id", "name", "region", "lat", "lon")},
        "fetched_at": now.isoformat(),
        "office": meta["gridId"],
        "grid": [meta["gridX"], meta["gridY"]],
        "grid_update_time": grid.get("updateTime"),
        "forecast_update_time": fc.get("updateTime") or fc.get("generatedAt"),
        "urls": {"grid": meta["forecastGridData"], "forecast": meta["forecast"]},
    }
    if (prev := last_record(out_dir)) and all(
            prev.get(k) == rec[k] for k in ("grid_update_time", "forecast_update_time")):
        return f"{p['id']}: unchanged since {rec['grid_update_time']}"

    s = series(grid)
    rec["totals"] = {key: {f"{h0}-{h1}h": window_total(s[key], now, h0, h1) for h0, h1 in WINDOWS_H}
                     for key in ("snow_in", "qpf_in", "ice_in")}
    rec["accumulation_grid_ends"] = s["snow_in"][-1][1] if s["snow_in"] else None
    rec["periods"] = [{"name": x["name"], "start": x["startTime"], "end": x["endTime"],
                       "temp_f": x["temperature"] if x.get("temperatureUnit") == "F" else None,
                       "pop": (x.get("probabilityOfPrecipitation") or {}).get("value"),
                       "short": x["shortForecast"]} for x in fc["periods"]]
    rec["series"] = s

    if not p["private"]:
        obs = get(f"{API}/stations/{p['id']}/observations/latest", "obs")["properties"]
        c = (obs.get("temperature") or {}).get("value")
        rec["latest_observation"] = {"time": obs.get("timestamp"), "text": obs.get("textDescription"),
                                     "temp_f": None if c is None else round(c * 9 / 5 + 32, 1)}

    rec["sha256"] = hashes
    write_json(out_dir / f"{stamp(now)}.json", rec)
    t = rec["totals"]["snow_in"]
    return (f"{p['id']}: new forecast (grid {rec['grid_update_time']}); "
            f"snow 0-24h {t['0-24h']}\", 0-72h {t['0-72h']}\"; precip 0-72h {rec['totals']['qpf_in']['0-72h']}\"")


def main(ids: list[str]) -> int:
    now = utc_now()
    pts = [p for p in load_points() if not ids or p["id"] in ids]
    failed = 0
    for p in pts:
        try:
            print(run_point(p, now))
        except Exception as e:  # keep going; one bad gridpoint shouldn't lose the others
            failed += 1
            print(f"{p['id']}: FAILED {e}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
