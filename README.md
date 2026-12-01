# European IPO Tracker

Pricing outcomes and first-day trading for large European IPOs (2024–2026), with an optional aftermarket module that measures returns against the local index.

## Structure

```
data/deals.csv              hand-verified deal terms, one row per IPO, with source links
pipeline/build_dataset.py   computes metrics and writes docs/data.js
docs/index.html             research note (start page)
docs/dashboard.html         analytical dashboard
docs/style.css              shared styles
docs/data.js                generated dataset loaded by the site
```

## Run

```bash
pip install pandas yfinance
python pipeline/build_dataset.py            # deal terms + day-one metrics
python pipeline/build_dataset.py --prices   # adds 1M/3M/6M/12M returns vs local index
```

Open `docs/index.html` in a browser. To publish it, push the repo to GitHub and in Settings → Pages choose "Deploy from a branch", branch `main`, folder `/docs`.

## Automatic updates

A GitHub Action (`.github/workflows/update-data.yml`) reruns the pipeline with prices every Monday, whenever `data/deals.csv` or the pipeline changes, and on demand from the Actions tab. It commits the new `docs/data.js`, and GitHub Pages republishes the site. If a first-day close is missing in the CSV, the Action fills it from Yahoo Finance and links that as the source.

## Adding a deal

Add a row to `data/deals.csv`. Leave `range_low`/`range_high` empty for fixed-price offers, and leave `first_open`/`first_close` empty if you can't verify them. Every row needs a source URL for its pricing and one for its first-day trade. Then rerun the pipeline.

## Metrics

- Range position = (offer − low) / (high − low); 1 = top of range, 0 = bottom.
- Day-one return = first close / offer − 1.
- Aftermarket excess = stock return from the offer price − benchmark return from the close before listing.

See the Methodology and Limitations sections on the site.
