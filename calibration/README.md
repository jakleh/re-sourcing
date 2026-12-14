# calibration/: point-in-time origination calibration (kill-test)

A separate module; the radar deliverables in the repository root are untouched (SHA-256 baseline in
`baseline_root_manifest.json`, checked by `verify_calibration.py`).

**Read first**

- `CALIBRATION_BRIEF.md`: verdict, results, held-out replication, caveats, sources, and the verification output.
- `calibration_report.html`: the same results as a self-contained page (light and dark mode).
- `crm_handoff.csv` + `CRM_HANDOFF.md`: one row per eligible sale (587) and live-watchlist building (30), public
  records filled, CRM columns blank, so a brokerage can join it to its own CRM on BBL.
- `historical_calibration_results.csv` (the 350 cohort buildings and their features), `live_watchlist.csv` (top 10),
  `calibration_stats.csv`, `PREREGISTRATION.md` (definitions committed before any feature was computed).

**Run** (Python 3 with duckdb, pandas, numpy, scipy)

```
python3 run_calibration.py replay   # rebuild calibration.duckdb from data/raw with zero network calls
python3 outputs_cal.py              # regenerate the brief, report and CSVs from calibration.duckdb
python3 verify_calibration.py       # the gate; exit code 0 only if every check passes
python3 run_calibration.py live     # cache first, then network; every request counts toward the 300 cap
```

`data/raw/` holds every NYC Open Data response (gzip) with its URL and SHA-256 in `data/raw/index.tsv`; every
request is logged in `logs/http_ledger.tsv`. The 13 bkrea.com pages are not committed (third-party content); their
hashes are in the index, and `live` mode re-fetches them if the cache is empty.
