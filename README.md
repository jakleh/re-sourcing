# re-sourcing: Retail Anchor Distress Radar (Manhattan)

Maps real Manhattan **Starbucks** (NYC DOHMH inspections) and **CVS** (NYS Retail Food Stores) locations to
NYC tax lots (BBL), joins them to **PLUTO**, strips out condos and institutional/mega-tower owners, and ranks
the private landlords most exposed if that anchor leaves. Built as a 1-to-many origination screen.

**Start with `MORNING_BRIEF.md`**, then open `report.html` in a browser.

## Run it

```bash
./run_live.sh                                   # live pull -> radar.duckdb -> deliverables -> verify (about 2 min)

python3 pipeline.py --mode replay               # rebuild from the saved pull in data/raw, zero network calls
python3 outputs.py && python3 verify.py         # regenerate deliverables, run the verification gate

python3 pipeline.py --mode mock                 # MOCK_OFFLINE synthetic fixture (tests only, not real data)
```

## Files

| File | What it is |
|---|---|
| `pipeline.py` | Deterministic stages (preflight, ingest_dohmh, ingest_nys_cvs, geosearch_bbl, pluto_join, filter_hygiene, score_and_rank, sanity_check), each logged to `pipeline_runs` |
| `http_client.py` | Polite HTTP: 0.2 s spacing, backoff on 429/5xx, 150-call cap, raw responses saved with SHA-256 |
| `outputs.py` | Writes `MORNING_BRIEF.md`, `report.html`, `top_10_landlords.csv`, `tier_a_closed_landlords.csv` |
| `verify.py` | Verification gate (pipeline health, BBL counts, hygiene, Tier A/B separation, independent distance recompute, brief traceability) |
| `corporate_signals.json` | Layer 1: cited Starbucks and CVS facts, including the 7 Sept 2026 Manhattan closures |
| `mock_fixture.py`, `fixtures/mock_offline/` | Synthetic fixture for offline testing; every owner is named `MOCK_OFFLINE …` |
| `data/raw/` | Raw API responses from the live pull (when present), indexed in `data/raw/index.tsv` |

No LLM APIs, no API keys. Python 3.9+, `duckdb`, `pandas`, `requests`.
