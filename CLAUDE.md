# weather

Colin's project for forecasting weather and climate in **Maine for winter 2026–27**, with a **public-facing
dashboard**.

## Goals

- Make real, checkable seasonal and sub-seasonal forecasts for Maine (temperature, snow, cold outbreaks, big storms).
- Publish them on a public dashboard, and track how the forecasts do against what actually happens.

## Hosting

The dashboard is public. Hosting isn't decided yet: either GitHub Pages or Cloudflare, served at
**weather.builditbox.net**. Ask before choosing one, deploying, or touching DNS.

## Because this is public

- Assume everything committed here will be seen by the world.
- No personal details, private chat content, API keys or tokens in the repo. Keep secrets in env vars or untracked
  files, and list those files in `.gitignore`.
- Cite data sources (NOAA CPC, NWS, NCEI, etc.) on the dashboard, and label which numbers are official forecasts and
  which are ours.

## Contents

- `macaroni-index-maine-winter-2026-27.pdf`: the first, playful pass. "MACARONI" is a made-up index built from NOAA CPC's
  16 Nov 2026 ENSO briefing (strong east-Pacific El Niño, RONI ≈ +2.3°C for DJF). It scored the winter 29.4/100
  ("Soggy"): mild, with below-normal snow outside northern Maine. Its weights are hand-tuned, so use it as a starting
  hypothesis to test, not as a model. The Markdown source lives in `~/life/weather/`.

## Working norms

- Prefer official data feeds over scraped pages, and record where every input came from and when it was fetched.
- When forecasting, write down the forecast and its date *before* the outcome is known so it can be scored later.
- Commit only when Colin asks. The default branch is `main`.
