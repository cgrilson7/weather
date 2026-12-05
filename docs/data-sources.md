# Data sources

Every number on the dashboard comes from one of these. **Official** means it's published by NOAA or another
agency and we only store it. **Ours** means we computed it, and the dashboard labels it that way.

Status: ✅ fetched by code in `fetch/` · 🔜 planned next · 💤 later or off-season

## Forecast points

Public points are the Maine ASOS airport stations in `config/stations.json`. They're chosen so every forecast can be
scored against official observations at the same spot, and to cover the regions that matter for snow:

| ID | Place | Region | NWS office |
|---|---|---|---|
| KPWM | Portland | south coast | GYX (Gray) |
| KIZG | Fryeburg | western foothills | GYX |
| KAUG | Augusta | interior | GYX |
| KRKD | Rockland | midcoast | GYX |
| KBGR | Bangor | interior | CAR (Caribou) |
| KBHB | Bar Harbor | downeast coast | CAR |
| KHUL | Houlton | north | CAR |
| KCAR | Caribou | north | CAR |

Private points (a home, a camp) go in `config/locations.private.json`, which is gitignored. Their output goes to
`data/private/`, which is gitignored too. See `config/locations.private.example.json`.

## Short range (0–7 days): official NWS

| Status | Source | What | Access | Updates |
|---|---|---|---|---|
| ✅ | NWS API `api.weather.gov` | Point forecast text periods, plus the 2.5 km forecast grid: max/min temp, snowfall, liquid precip (QPF), ice | JSON, no key; needs a User-Agent | Several times a day per office |
| ✅ | NWS API, `/stations/{id}/observations/latest` | Latest ASOS observation | JSON | Hourly |
| 🔜 | National Blend of Models (NBM) | Probabilistic point guidance, e.g. P(snow ≥ 6″), percentiles | NOMADS / AWS `noaa-nbm` | Hourly |
| 🔜 | WPC winter weather probabilities | P(snow ≥ 4/8/12″), P(ice ≥ 0.25″), day 1–3 | wpc.ncep.noaa.gov GIS | 2× daily |
| 🔜 | NWS GYX / CAR products | Area Forecast Discussions, Winter Storm Severity Index | NWS API `/products` | As issued |

Note: the NWS grid carries snow, QPF and ice only about **72–78 hours** out (temperatures go 7–8 days). Each
archived record states where the accumulation grid ends (`accumulation_grid_ends`).

## Sub-seasonal and seasonal: official NOAA CPC

| Status | Source | What | Access | Updates |
|---|---|---|---|---|
| ✅ | CPC 6–10 and 8–14 day outlooks | Tercile probabilities (above, near, below normal) for temperature and precip | KMZ polygons, `ftp.cpc.ncep.noaa.gov/GIS/us_tempprcpfcst/` | Daily |
| ✅ | CPC week 3–4 outlook | Same, weeks 3–4 | Same folder | Weekly (Fri) |
| 🔜 | CPC monthly and 3-month outlooks | Same, for the month and season ahead | CPC GIS | Monthly (3rd Thu), plus month-end update |
| 🔜 | CPC ENSO diagnostic discussion, RONI | El Niño state; MACARONI's input | cpc.ncep.noaa.gov | Monthly (2nd Thu) |
| 🔜 | Teleconnection indices: AO, NAO, PNA | Daily values and GEFS forecasts; key for Maine cold outbreaks | CPC | Daily |

## Model guidance (for "where the models disagree")

These are the same models Tropical Tidbits maps, pulled from the agencies that run them.

| Status | Model | Source |
|---|---|---|
| 🔜 | GFS, GEFS, NAM, HRRR, HAFS (NOAA) | NOMADS / AWS Open Data (`noaa-gfs-bdp-pds`, etc.) |
| 🔜 | ECMWF IFS, AIFS, ensemble | ECMWF Open Data |
| 🔜 | CMC GDPS, RGEM, GEPS (Canada) | MSC Datamart |
| 💤 | ICON (Germany) | DWD Open Data |
| — | UKMET | Mostly restricted; skipped |

These come as GRIB2 files, so pulling them will need a GRIB reader (`eccodes`/`cfgrib`). That's the first
non-standard-library dependency.

## Observations, for scoring

| Status | Source | What |
|---|---|---|
| 🔜 | NWS daily climate reports (CLI / CF6) for PWM, BGR, CAR, AUG | Official daily max/min, precip, snowfall, snow depth |
| 🔜 | NCEI GHCN-Daily | Quality-controlled daily obs, and 1991–2020 normals |
| 🔜 | CoCoRaHS | Volunteer snow and precip reports; dense coverage |
| 🔜 | NOHRSC | Gridded snow depth and SWE analysis |
| 💤 | NDBC / NERACOOS buoys, NOAA tide gauges (Portland 8418150) | Gulf of Maine waves, surge, coastal flooding |

## Tropical (Aug–Oct for Maine; season ended 30 Nov)

| Status | Source | What |
|---|---|---|
| 💤 | NHC | Official advisories, cones, wind-speed probabilities (GIS, RSS) |
| 💤 | NHC ATCF a-decks | Model track and intensity guidance, as in spaghetti plots |
| 💤 | CSU, NOAA CPC, TSR seasonal hurricane outlooks | Season-ahead counts |
| link | [Tropical Tidbits](https://www.tropicaltidbits.com) (Levi Cowan) | Multi-model maps and analysis. Linked and credited, not scraped; it has no API. |

## Provenance

- Each archived record carries its source URLs, fetch time (UTC) and the SHA-256 of what was downloaded. Raw bytes and
  a full download log (`data/raw/fetch-log.jsonl`) stay local in `data/raw/` (gitignored: large and re-fetchable).
- Compact, dated forecast records go in `data/archive/` (committed). The commit history is the proof that each forecast
  existed before the weather happened.
- NWS records are written only when NWS issues a new forecast, and CPC records once per issue date, so frequent runs
  don't bloat the repo.

## Running

Automatic: `.github/workflows/collect.yml` runs both fetchers hourly on GitHub Actions and commits any new records in
`data/archive/`. GitHub may delay scheduled runs by a few minutes or more at busy times.

By hand:

```sh
python3 fetch/nws.py        # NWS point forecasts for all stations
python3 fetch/nws.py KPWM   # one station
python3 fetch/cpc.py        # CPC 6-10, 8-14, week 3-4 outlooks
```

Standard library only (Python 3.10+). Set `WEATHER_USER_AGENT` to override the generic User-Agent sent to NWS.
