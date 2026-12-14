# calibration/: point-in-time origination calibration (kill-test)

A separate module; the radar deliverables in the repository root are untouched (SHA-256 baseline in
`baseline_root_manifest.json`, checked by `verify_calibration.py`).

**Read first**

- `CALIBRATION_BRIEF.md`: verdict, results, held-out replication, the post-hoc sibling-sale follow-up and sweep of cut
  points, caveats, sources, and the verification output.
- `calibration_report.html`: the same results as a self-contained page (light and dark mode).
- `crm_handoff.csv` + `CRM_HANDOFF.md`: one row per eligible sale (587) and live-watchlist building (30), public
  records filled, CRM columns blank, so a brokerage can join it to its own CRM on BBL.
- `historical_calibration_results.csv` (the 350 cohort buildings and their features), `live_watchlist.csv` (top 10),
  `calibration_stats.csv`, `sweep_grid.csv` (every rule the post-hoc sweep tried), `PREREGISTRATION.md` (definitions
  committed before any feature was computed; Addendum A fixes the post-hoc follow-up's hypothesis and decision rule
  before its data was pulled; Addendum B fixes the sweep's grid, search correction and winner rule before it was run).
- Post-hoc follow-up: `stage7_followup.py` tests, on held-out data only, whether a sponsor's recent sale of another
  building goes with fewer sales of the subject. Its tables in `calibration.duckdb` start with `followup_`; it never
  changes a primary verdict.
- Recording-office correction (2026-12-14, after the first results): ACRIS `recorded_borough` is the office a
  document was filed in, not the property's borough. Stage 1b (`recording_offices` in `stage1_cohorts.py`) pulls every
  other office with the Stage 1 filters into `acris_master_other_offices`; every ACRIS history lookup reads
  `acris_master_all` (office 1 plus the rest). The `*_office1` tables keep the first run's view, `stage8_office_fix.py`
  lays out every affected number as first reported and as corrected (`recording_office_fix`,
  `recording_office_flag_changes`), and `sale_frame_office_gap` lists the 8 eligible sales the office-1 frame missed.
- Post-hoc sweep (Addendum B): `stage9_sweep.py` (committed with the addendum and unchanged since) tries 75 cut points,
  signs and combining rules for Axis A and B2 on the primary sample, corrects each for the search with 10,000 label
  shuffles (single-step maxT per axis), and tests the strongest positive rule per axis once on the held-out sales.
  Tables `sweep_grid` (every rule; also `sweep_grid.csv`, where rules that no building triggers have a blank lift,
  odds ratio and z) and `sweep_winners` (the held-out tests). It never changes a pre-registered verdict.

**Run** (Python 3 with duckdb, pandas, numpy, scipy)

```
python3 run_calibration.py replay   # rebuild calibration.duckdb from scratch from data/raw, zero network calls
python3 outputs_cal.py              # regenerate the brief, report and CSVs from calibration.duckdb
python3 verify_calibration.py       # the gate; exit code 0 only if every check passes
python3 run_calibration.py live     # cache first, then network; every request counts toward the 300 cap
```

`data/raw/` holds every NYC Open Data response (gzip) with its URL and SHA-256 in `data/raw/index.tsv`; every
request is logged in `logs/http_ledger.tsv`. The 13 bkrea.com pages are not committed (third-party content); their
hashes are in the index, and `live` mode re-fetches them if the cache is empty.

Some cached responses are no longer read by the pipeline but stay, since they count toward the 300-request cap and
document what the first run saw: `acris_master_outer_deeds/` and `acris_master_outer_deeds_holdout/` (the first run's
office 2-5 deed pulls for siblings outside Manhattan; `verify_calibration.py` reads them to confirm the "as first
reported" view), the earlier URL versions in `acris_parties_sibling_deeds/` and `hpd_contacts_sibling_owners/` (from
before the correction added sibling deeds), and two one-off diagnostic counts (`diagnostic_outer_deed_coverage/`,
`diagnostic_rb2to5_volume/`). The `step0*` directories (schema, vocabulary and volume probes made before the build) and
bkrea.com's `robots.txt` and `sitemap.xml` were never pipeline inputs.
