# Spend It Right

Creator campaign planning from a plain-language brief: trend forecasts, performance prediction,
authenticity checks and budget optimisation, with the uncertainty shown.

## Run

Needs Python 3.11+ and Node 20+. Commands are for Windows; on macOS or Linux use `.venv/bin/python`.

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python -m sir.fetch       # about 1.7 GB from Zenodo
    .venv\Scripts\python -m sir.convert     # writes data/*.csv
    .venv\Scripts\python -m sir.evaluate    # trains, saves models/, writes metrics.json
    cd web && npm install && npm run build && cd ..
    .venv\Scripts\python -m sir.server      # http://127.0.0.1:8000

Tests (build the web app first; the browser tests use Microsoft Edge and are skipped without it):

    .venv\Scripts\python -m pip install -r requirements-dev.txt
    .venv\Scripts\python -m pytest -q

Optional: set `GEMINI_API_KEY` to let Gemini read briefs the rules cannot, and to run the LLM baseline.
This path has not been tested with a real key.

Docker (not yet tested): `docker build -t spend-it-right . && docker run -p 8000:8000 spend-it-right`.

## Using it

Brief, Plan, Creators, Compare and History, with model evidence under "Data and accuracy". Every change
makes a new saved version; an approved version is never altered. Plans export to PDF and CSV.

## How it fits together

    brief -> brief.py -> Planner (core.py)
                           |- Trend Scout       trends.py    ARIMA on weekly tag share
                           |- Influencer Intel  model.py     XGBoost quantiles + conformal ranges
                           |- Campaign Auditor  audit.py     rules, Isolation Forest, LOF, TF-IDF fit
                           '- Budget Optimiser  optimiser.py integer programme (SciPy)
    server.py (FastAPI, SQLite plan versions)  ->  web/ (React, Recharts)

## Data

[YouNiverse](https://zenodo.org/records/4650046) (Horta Ribeiro & West, ICWSM 2021), CC BY 4.0.
2,262 creators and 305,236 videos from January 2017 to August 2019. Creators appear only as numbers.
Only the first 320 MB of the video file is used, so this is not a random sample of YouTube.

## Results (`metrics.json`)

Tested on 45,006 videos published from 3 July 2019. Error is mean absolute error of the logarithm.

| Target | Model | Creator's recent median | Actuals inside the 80% range |
|---|---|---|---|
| Views | 0.788 | 0.804 | 78% |
| Likes | 0.656 | 0.669 | 82% |
| Comments | 0.658 | 0.664 | 86% |

- The model is only **slightly better** than a creator's recent median (about 1-2%).
- Trends: ARIMA (0.163 points) is about equal to an 8-week average (0.166).
- Portfolio, 60 campaigns, per rupee: 36% more views than picking by recent views (ahead in 70%).
  The much larger gap over "most followed" mostly reflects the simulated prices, which rise with followers.
- Auditor: 26% of creators get at least one flag. Inflating followers 12x in 45 real creators raised
  their flag rate from 31% to 56%, so it misses many such cases.

## Limits

- Data ends in 2019, is English-language and not specific to India.
- Views, likes and comment counts were recorded when the data was collected, after publication.
  This also affects the history features.
- Creator prices are simulated. Audience age and location are unknown.
- No comment text, so comment authenticity runs only on comments pasted in.
- No labelled fraud cases, so flags are reasons to review, not findings.
- No login. Meant for local use.

## Still missing from the brief

Technical report (PDF), two-minute demo video, public deployment, GitHub repository, LLM baseline result.
SQLite is used instead of PostgreSQL, plain CSS instead of Tailwind, and no agent framework.
