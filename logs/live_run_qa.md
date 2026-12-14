# Live data pull: run log and data-quality notes (2026-12-14 UTC)

These notes cover the data pull only. They are not the brief. Every figure comes from `radar.duckdb`, which
`python3 pipeline.py --mode replay` rebuilds from `data/raw/` with zero HTTP calls, or from the saved
GeoSearch responses in `data/raw/geosearch_bbl/`.

## Runs
- **Run 1** (`logs/live_run1_failed_console.log`): `--mode live` made 6 HTTP calls. Pre-flight, `ingest_dohmh`
  and `ingest_nys_cvs` finished. It then stopped in `geosearch_bbl` with
  `AttributeError: 'float' object has no attribute 'strip'`. The cause is that DOHMH camis 50118707 has a null
  `building`. pandas 3.0.5 returns SQL NULL text as NaN, which is a float, so `(r.building or "").strip()` failed.
- **Fix** (commit "Make DOHMH geocode text NaN-safe under pandas 3"): a new `txt()` helper maps None and NaN to ''.
  It is used for the GeoSearch query text and in `norm_street()`. The output is identical for every non-null
  value, and the mock run gives the same stage results as before.
- **Run 2** (`logs/live_run_console.log`): `--mode live --use-cache` made 71 new HTTP calls and read 6 from
  `data/raw/`. All 8 stages returned `ok`. In total the pipeline made 77 of its 150 allowed HTTP calls
  (index.tsv: 4 preflight, 1 DOHMH, 1 NYS, 68 GeoSearch, 3 PLUTO). There were also 4 one-off curl connectivity checks.
- **Replay** rebuilt identical tables with 0 HTTP calls: store_locations, pluto_lots, scored_stores, tier_a,
  tier_b_top10, sanity_check, geosearch_results/exceptions and excluded_condos/institutional.
- **Environment:** Python 3.13.18, pandas 3.0.5, duckdb 2.0.1, requests 2.34.2.

## Caveats for the brief
1. **The GeoSearch confidence gate lets fallback matches through.** GeoSearch returns confidence 1.0 for
   `match_type=exact` (24 of 68 responses) and 0.8 for `fallback` (43 of 68). One response had no features.
   The spec's `confidence >= 0.8` rule therefore accepts every fallback. Of the 64 accepted matches, three resolved to a different lot:
   - SBUX 41642422 `49 1/2 1 AVENUE` matched `2033 1/2 1 AVENUE` (BBL 1016760030), which is in East Harlem rather than
     the East Village. It is scored as an open, eligible store (not in the Tier B top 10). Its GeoSearch
     coordinates feed the nearest-sibling distances and the sanity check.
   - SBUX 41600160 `11011109 AVENUE OF THE AMERICAS` (a bad DOHMH house number) matched `64 AVENUE OF THE AMERICAS`
     (BBL 1002270033). It is excluded by hygiene (PLUTO ownertype C), but its coordinates still feed the
     nearest-sibling distances and the sanity check.
   - CVS 629236 `300 PARK AVE SOUTH` matched `300 PARK AVENUE` (BBL 1012850036). It is excluded as a building over
     250k sf, but its coordinates still feed the CVS nearest-sibling distances.
   - Two more fallbacks differ from the query but probably point at the right building, and both are excluded anyway:
     closure C2 `15 Carlisle St` matched `13 CARLISLE STREET` (BBL 1000537502, condo RM), and SBUX 50104174
     `240 E GREENWICH ST` matched `240 GREENWICH STREET` (DBA `STARBUCKS (BNY MELLON)`, institutional).
   - A stricter rule would drop the three wrong lots: accept `exact` matches, and accept `fallback` only when both
     the house number and the street match.
2. **DOHMH files some non-Manhattan stores under boro=Manhattan.** JFK airport (50160505) and
   `TERMINAL C LEVEL 2 CONCOURSE E` (50118707) geocoded to Queens and were dropped as `not_manhattan`.
   `0 GRAND CENTRAL STATION TERMINAL` (40909205) returned no features. Of the 148 open Starbucks, 145 have coordinates.
3. **The sanity check is not statistically significant.** Median distance to the nearest sibling is 0.127 mi for
   the closed stores and 0.138 mi for the open ones. The means are 0.175 and 0.183 mi. The one-sided permutation
   p-value is 0.348 (20,000 draws, seed 42). The direction fits the thesis, but with n=7 it cannot be told apart from chance.
4. **Tier A holds 3 of the 7 closures:** C3 50 Lexington, C6 125 Chambers and C7 125 St. Marks. The other four were excluded:
   C1 11 Penn Plaza (Vornado entity, 1,103,075 sf), C2 15 Carlisle (condo RM), C4 99 Wall (condo RM,
   `99 WALL CONDOMINIUM`) and C5 100 William (377,120 sf). C1 and C6 matched their DOHMH record by BBL only. DOHMH
   lists them at `399 7 AVENUE` and `95 WEST BROADWAY`.
5. **The concentration fallbacks inflate Tier B.** Ranks 1 and 5 use PLUTO comarea because retailarea is 0. Ranks 2
   and 6 are CVS stores with no NYS square_footage (11 of 55 CVS lack it), so they use PLUTO retailarea. All four
   show 100% concentration, but that is the building's share, not the anchor's own.
   NYS square_footage is rounded (values such as 2,000, 5,000 and 20,000). For rank 8, NYS reports 20,000 sf
   against a PLUTO bldgarea of 18,907, and the score caps it at 100%.
6. **Rank 5's owner is a nonprofit.** `SYMPHONY SPACE INC` is a nonprofit arts organization, and the
   institutional keyword list does not catch nonprofits.
7. **Hygiene removes two-thirds of the lots.** Of 199 PLUTO lots, 60 were dropped as condos and 72 as
   institutional or mega-tower, leaving 67 private lots.
8. **Display cleanup.** NYS street names carry `#` padding (for example `75 CHRISTOPHER ST###`). PLUTO owner names
   are shown exactly as recorded (for example `HI   REST REALTY CO.,`).
