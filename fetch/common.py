"""Shared helpers for the data fetchers: HTTP with retries, provenance logging, paths.

Standard library only, so the fetchers run anywhere with Python 3.10+.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DATA = ROOT / "data"
RAW = DATA / "raw"            # gitignored: full downloads
ARCHIVE = DATA / "archive"    # committed: compact, dated forecasts for scoring
PRIVATE = DATA / "private"    # gitignored: output for private points
FETCH_LOG = RAW / "fetch-log.jsonl"  # local only; archive records carry their own URL, time and SHA-256

# api.weather.gov asks for an identifying User-Agent. Keep it generic (no personal email);
# override with WEATHER_USER_AGENT if NWS ever needs a contact.
USER_AGENT = os.environ.get(
    "WEATHER_USER_AGENT", "weather.builditbox.net forecast archive (Maine winter 2026-27)"
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def stamp(dt: datetime) -> str:
    """Filesystem-safe UTC timestamp, e.g. 20261205T2215Z."""
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%MZ")


def http_get(url: str, accept: str = "*/*", tries: int = 4) -> bytes:
    """GET with retries. api.weather.gov gridpoint endpoints return transient 500/503s often."""
    last: Exception | None = None
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError) as e:
            last = e
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed after {tries} tries: {last}")


def fetch(source: str, url: str, name: str, fetched_at: datetime, accept: str = "*/*",
          raw_root: Path = RAW) -> bytes:
    """Download url, keep the raw bytes under data/raw/, and log where and when it came from."""
    body = http_get(url, accept)
    raw_path = raw_root / source / fetched_at.strftime("%Y-%m-%d") / f"{stamp(fetched_at)}_{name}"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_bytes(body)
    if raw_root == RAW:  # private fetches stay out of the committed log
        log({"source": source, "url": url, "fetched_at": fetched_at.isoformat(),
             "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
             "raw": str(raw_path.relative_to(ROOT))})
    return body


def log(entry: dict) -> None:
    FETCH_LOG.parent.mkdir(parents=True, exist_ok=True)
    with FETCH_LOG.open("a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=False) + "\n")


def load_points(include_private: bool = True) -> list[dict]:
    """Public stations, plus private points if config/locations.private.json exists."""
    pts = [dict(s, private=False) for s in json.loads((CONFIG / "stations.json").read_text())["stations"]]
    priv = CONFIG / "locations.private.json"
    if include_private and priv.exists():
        pts += [dict(s, private=True) for s in json.loads(priv.read_text())["stations"]]
    return pts


_DUR = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?$")


def parse_valid_time(s: str) -> tuple[datetime, datetime]:
    """NWS grid validTime 'start/duration', e.g. '2026-12-05T18:00:00+00:00/PT6H'."""
    start_s, dur_s = s.split("/")
    m = _DUR.match(dur_s)
    if not m:
        raise ValueError(f"unrecognised duration {dur_s!r}")
    d, h, mi = (int(x or 0) for x in m.groups())
    start = datetime.fromisoformat(start_s)
    return start, start + timedelta(days=d, hours=h, minutes=mi)
