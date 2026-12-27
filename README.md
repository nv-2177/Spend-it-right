# Spend It Right

Creator campaign planning from a plain-language brief: trend forecasts, performance prediction,
authenticity checks and budget optimisation, with the uncertainty shown.

**Everything runs on simulated data.** Creators, posts, comments, prices and every result are generated
by the app from a fixed seed. Nothing here describes a real person or channel.

## Run

Needs Python 3.11+ and Node 20+. Commands are for Windows; on macOS or Linux use `.venv/bin/python`.

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    cd web && npm install && npm run build && cd ..
    .venv\Scripts\python -m sir.server      # http://127.0.0.1:8000

No data files, API keys or internet are needed after the installs. The first start, and the first start after a code change, generates what is missing,
trains the models and evaluates them, which takes about two minutes. Everything generated is in `data/`;
delete that folder to rebuild it, along with saved plans.

Tests (build the web app first; the browser tests use Microsoft Edge and are skipped without it):

    .venv\Scripts\python -m pip install -r requirements-dev.txt
    .venv\Scripts\python -m pytest -q

Optional and untested with a real key: `GEMINI_API_KEY` lets Gemini read briefs the rules cannot.
Docker (not yet tested): `docker build -t spend-it-right . && docker run -p 8000:8000 spend-it-right`.

## How the budget works

There is one budget. The box follows the brief; if you type a different number you are asked which to
use, and after planning both show the value used. The smallest workable budget is calculated from the
current prices and limits (30% per creator, at least 4 creators, 50% per category, 10% reserve).

## Briefs, questions and changes

A brief can name a product by another word ("sun cream", "earbuds", a few Hindi terms). For a product
with no preset, pick the creator categories and the brief's own words are used to match creators.
Changes and questions can be typed: "increase the budget by 20%", "change the objective to awareness",
"why was Creator 0012 given a lower budget?", "how confident are you?". Anything the data cannot support
(audience match, unique reach, shares, real prices, past campaign results) is listed in the app as
unavailable, with the reason. Without an API key, or if the model call fails, rules read the brief.

## How it fits together

    brief -> brief.py -> Planner (core.py)
                           |- Trend Scout       trends.py    ARIMA on weekly tag share
                           |- Influencer Intel  model.py     XGBoost quantiles + conformal ranges
                           |- Campaign Auditor  audit.py     rules, Isolation Forest, LOF, comment text, TF-IDF fit
                           '- Budget Optimiser  optimiser.py integer programme (SciPy)
    data.py (simulator)   server.py (FastAPI, SQLite plan versions)   web/ (React, Recharts)

## Results on the simulated data

These show the pipeline recovers patterns that were built into the generator. **They are not evidence of
accuracy on real creators.** Error is mean absolute error of the logarithm, on the newest 15% of posts.

| Target | Model | Creator's recent median | Actuals inside the 80% range |
|---|---|---|---|
| Views | 0.320 | 0.330 | 80% |
| Likes | 0.360 | 0.368 | 79% |
| Comments | 0.375 | 0.378 | 87% |

- Portfolio, 60 campaigns, per rupee: 33% more views than picking by recent views (ahead in 90%).
- Trends: ARIMA (0.90 points) is no better than an 8-week average (0.89).
- Auditor: flags 48 of 51 planted suspicious accounts, but flags 162 in total, so only 30% of flags are planted ones.

## Limits

- Real behaviour is far messier than the generator. Audience age and location are not simulated.
- Flags are reasons to review, never proof of fraud.
- No login. Meant for local use.

## Still missing from the original brief

Technical report (PDF), demo video, public deployment and an LLM prediction baseline.
