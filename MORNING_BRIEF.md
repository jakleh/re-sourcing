# MORNING BRIEF: Retail Anchor Distress Radar (Manhattan, Starbucks + CVS)

> **⚠️ MOCK_OFFLINE: NOT REAL DATA.** Every owner, BBL, square footage, distance and score in the tables below is synthetic fixture data (owners are literally named `MOCK_OFFLINE …`, BBLs sit in tax blocks that do not exist). The build container's network refused all four NYC/NY endpoints. Run `./run_live.sh` on your MacBook to rebuild this file, `report.html` and both CSVs from the live APIs. The corporate context and citations below **are** real and verified.

Generated 2026-12-14T04:47:02+00:00 UTC · run `mock-20261214T044702Z` · mode **MOCK_OFFLINE**

## Executive summary

- **What succeeded:** all 8 of 8 pipeline stages finished and logged to `pipeline_runs`. Starbucks: 122 DOHMH inspection rows collapsed to 49 unique stores (47 still open after removing the cited closures). CVS: 30 NYS retail-food licenses. Unique Manhattan BBLs resolved: **52 Starbucks, 28 CVS**. The corporate context is verified against primary sources (Starbucks' own letters, AP, Forbes, Healthcare Dive) and cited below.
- **What adapted:** the build container's cloud network refused all four endpoints (HTTP 403 at the proxy), so the pipeline and `verify.py` were built and tested on a labeled MOCK_OFFLINE fixture and `run_live.sh` was added for a one-command live run. GeoSearch accepted 38 of 42 address lookups (confidence ≥ 0.8, borough Manhattan); 4 went to `geosearch_exceptions`.
- **Exclusions before ranking:** **4 condo lots** (4 store rows) and **6 institutional / mega-tower lots** (6 store rows) were removed; 67 private lots remained.
- **Sanity check:** Closed stores sat CLOSER to a sibling than open stores (median 0.123 vs 0.150 mi).
- **Leads:** Tier A has 5 private landlords of the 7 cited Sept 2026 closures (2 more were excluded, with reasons). Tier B ranks the top 10 open-store landlords (4 Starbucks, 6 CVS).

## Empirical sanity check: did the Sept 2026 closures sit closer to a sibling?

**Closed stores sat CLOSER to a sibling than open stores (median 0.123 vs 0.150 mi).** Directionally yes, but not convincingly: with only 7 closures, a random draw of 7 stores matches or beats that median with probability 0.303. Treat the cannibalization weight as a hypothesis, not a validated predictor.

| Group (pre-closure network) | Stores | Median nearest sibling (mi) | Mean (mi) | Share within 0.25 mi |
|---|---|---|---|---|
| Closed Sept 2026 (cited) | 7 | 0.123 | 0.113 | 100.0% |
| Open Manhattan Starbucks | 46 | 0.150 | 0.161 | 84.8% |

Method: Haversine distance from each store to the nearest other Manhattan Starbucks in the network as it stood before the closures (open stores plus the cited closures). One-sided permutation test, 20,000 draws, fixed seed 42, so the result is reproducible.

## Tier A: immediate dark-space leads (Starbucks closed Sept 2026, private landlords)

| Closed store (as reported) | BBL | Owner (PLUTO) | Bldg class | Bldg sq ft | Exposure basis | Share of bldg | Nearest sibling before closure (mi) | Score | Risk brief |
|---|---|---|---|---|---|---|---|---|---|
| 125 Chambers St., New York, NY 10007 | 1099900006 | MOCK_OFFLINE OWNER C6 LLC | K1 | 12,500 | PLUTO retailarea | 40.0% | 0.127 | 63.4 | MOCK_OFFLINE OWNER C6 LLC owns 105 SAMPLE ROAD (BBL 1099900006), a 12,500 sf, 20-floor class K1 building behind the Starbucks at 125 Chambers St. that closed in the Sept 2026 wave. PLUTO records 5,000 sf of retail space, 40.0% of the building's 12,500 sf; whether that space has been re-let since the closure is unverified, so it is the first question to ask. |
| 99 Wall St., New York, NY 10005 | 1099900004 | MOCK_OFFLINE OWNER C4 LLC | K1 | 18,000 | PLUTO retailarea | 24.0% | 0.113 | 57.3 | MOCK_OFFLINE OWNER C4 LLC owns 103 MOCK STREET (BBL 1099900004), an 18,000 sf, 5-floor class K1 building behind the Starbucks at 99 Wall St. that closed in the Sept 2026 wave. PLUTO records 4,320 sf of retail space, 24.0% of the building's 18,000 sf; whether that space has been re-let since the closure is unverified, so it is the first question to ask. |
| 15 Carlisle St., New York, NY 10006 | 1099900002 | MOCK_OFFLINE OWNER C2 LLC | K1 | 7,800 | PLUTO retailarea | 15.0% | 0.026 | 56.7 | MOCK_OFFLINE OWNER C2 LLC owns 101 FIXTURE AVENUE (BBL 1099900002), a 7,800 sf, 2-floor class K1 building behind the Starbucks at 15 Carlisle St. that closed in the Sept 2026 wave. PLUTO records 1,170 sf of retail space, 15.0% of the building's 7,800 sf; whether that space has been re-let since the closure is unverified, so it is the first question to ask. |
| 125 St. Marks Place, New York, NY 10009 | 1099900007 | MOCK_OFFLINE OWNER C7 LLC | K1 | 41,000 | PLUTO retailarea | 24.0% | 0.123 | 53.2 | MOCK_OFFLINE OWNER C7 LLC owns 106 MOCK STREET (BBL 1099900007), a 41,000 sf, 3-floor class K1 building behind the Starbucks at 125 St. Marks Place that closed in the Sept 2026 wave. PLUTO records 9,840 sf of retail space, 24.0% of the building's 41,000 sf; whether that space has been re-let since the closure is unverified, so it is the first question to ask. |
| 100 William St., New York, NY 10038 | 1099900005 | MOCK_OFFLINE OWNER C5 LLC | K1 | 12,500 | PLUTO retailarea | 12.0% | 0.249 | 39.8 | MOCK_OFFLINE OWNER C5 LLC owns 104 SAMPLE ROAD (BBL 1099900005), a 12,500 sf, 6-floor class K1 building behind the Starbucks at 100 William St. that closed in the Sept 2026 wave. PLUTO records 1,500 sf of retail space, 12.0% of the building's 12,500 sf; whether that space has been re-let since the closure is unverified, so it is the first question to ask. |

Excluded from Tier A (kept for transparency):

| Closed store (as reported) | BBL | Owner (PLUTO) | Reason |
|---|---|---|---|
| 11 Penn Plaza, W. 32nd St., New York, NY 10001 | 1099900001 | MOCK_OFFLINE OWNER C1 LLC | bldgarea > 250000 sf |
| 50 Lexington Ave., New York, NY 10010 | 1099900003 | MOCK_OFFLINE OWNER C3 LLC | condo class R4 |

## Tier B: top 10 exposed open-store landlords

| Rank | Chain | Address (PLUTO) | BBL | Owner (PLUTO) | Bldg sq ft | Exposure basis | Share of bldg | Nearest sibling (mi) | Score | Risk brief |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Starbucks | 127 TEST BOULEVARD | 1099020005 | MOCK_OFFLINE OWNER 23 LLC | 18,000 | PLUTO comarea (retailarea=0) | 100.0% | 0.140 | 91.0 | MOCK_OFFLINE OWNER 23 LLC owns 127 TEST BOULEVARD (BBL 1099020005), an 18,000 sf, 6-floor class K1 building where PLUTO records no retail area but 18,000 sf of commercial space, 100.0% of the building's 18,000 sf (share capped at 100%). The nearest other Starbucks is 0.140 mi away, inside the 0.25-mi overlap radius, and any exit would land on a single private owner; lease expiry is not public. |
| 2 | CVS | 177 SYNTHETIC PLACE | 1099630001 | MOCK_OFFLINE OWNER CVS28 LLC | 4,200 | NYS square_footage | 100.0% | 0.182 | 88.3 | MOCK_OFFLINE OWNER CVS28 LLC owns 177 SYNTHETIC PLACE (BBL 1099630001), a 4,200 sf, 3-floor class K1 building where NYS licenses the CVS at 4,500 sf, 100.0% of the building's 4,200 sf (share capped at 100%). The nearest other CVS is 0.182 mi away, inside the 0.25-mi overlap radius, and any exit would land on a single private owner; lease expiry is not public. |
| 3 | CVS | 156 FIXTURE AVENUE | 1099600006 | MOCK_OFFLINE OWNER CVS06 LLC | 12,500 | NYS square_footage | 100.0% | 0.186 | 87.2 | MOCK_OFFLINE OWNER CVS06 LLC owns 156 FIXTURE AVENUE (BBL 1099600006), a 12,500 sf, 5-floor class K1 building where NYS licenses the CVS at 14,500 sf, 100.0% of the building's 12,500 sf (share capped at 100%). The nearest other CVS is 0.186 mi away, inside the 0.25-mi overlap radius, and any exit would land on a single private owner; lease expiry is not public. |
| 4 | Starbucks | 128 TEST BOULEVARD | 1099020007 | MOCK_OFFLINE OWNER 25 LLC | 41,000 | PLUTO retailarea | 80.0% | 0.056 | 85.9 | MOCK_OFFLINE OWNER 25 LLC owns 128 TEST BOULEVARD (BBL 1099020007), a 41,000 sf, 2-floor class K1 building where PLUTO records 32,800 sf of retail space, 80.0% of the building's 41,000 sf. The nearest other Starbucks is 0.056 mi away, inside the 0.25-mi overlap radius, and any exit would land on a single private owner; lease expiry is not public. |
| 5 | CVS | 163 TEST BOULEVARD | 1099610005 | MOCK_OFFLINE OWNER CVS14 LLC | 4,200 | NYS square_footage | 100.0% | 0.229 | 85.5 | MOCK_OFFLINE OWNER CVS14 LLC owns 163 TEST BOULEVARD (BBL 1099610005), a 4,200 sf, 20-floor class K1 building where NYS licenses the CVS at 14,500 sf, 100.0% of the building's 4,200 sf (share capped at 100%). The nearest other CVS is 0.229 mi away, inside the 0.25-mi overlap radius, and any exit would land on a single private owner; lease expiry is not public. |
| 6 | CVS | 162 TEST BOULEVARD | 1099610004 | MOCK_OFFLINE OWNER CVS13 LLC | 7,800 | NYS square_footage | 100.0% | 0.229 | 85.1 | MOCK_OFFLINE OWNER CVS13 LLC owns 162 TEST BOULEVARD (BBL 1099610004), a 7,800 sf, 3-floor class K1 building where NYS licenses the CVS at 14,500 sf, 100.0% of the building's 7,800 sf (share capped at 100%). The nearest other CVS is 0.229 mi away, inside the 0.25-mi overlap radius, and any exit would land on a single private owner; lease expiry is not public. |
| 7 | Starbucks | 150 TEST BOULEVARD | 1099050003 | MOCK_OFFLINE OWNER 48 LLC | 12,500 | PLUTO retailarea | 80.0% | 0.120 | 84.6 | MOCK_OFFLINE OWNER 48 LLC owns 150 TEST BOULEVARD (BBL 1099050003), a 12,500 sf, 12-floor class K1 building where PLUTO records 10,000 sf of retail space, 80.0% of the building's 12,500 sf. The nearest other Starbucks is 0.120 mi away, inside the 0.25-mi overlap radius, and any exit would land on a single private owner; lease expiry is not public. |
| 8 | CVS | 152 TEST BOULEVARD | 1099600001 | MOCK_OFFLINE OWNER CVS01 LLC | 7,800 | NYS square_footage | 100.0% | 0.246 | 84.4 | MOCK_OFFLINE OWNER CVS01 LLC owns 152 TEST BOULEVARD (BBL 1099600001), a 7,800 sf, 3-floor class K1 building where NYS licenses the CVS at 11,000 sf, 100.0% of the building's 7,800 sf (share capped at 100%). The nearest other CVS is 0.246 mi away, inside the 0.25-mi overlap radius, and any exit would land on a single private owner; lease expiry is not public. |
| 9 | CVS | 175 FIXTURE AVENUE | 1099620008 | MOCK_OFFLINE OWNER CVS26 LLC | 12,500 | NYS square_footage | 100.0% | 0.268 | 83.1 | MOCK_OFFLINE OWNER CVS26 LLC owns 175 FIXTURE AVENUE (BBL 1099620008), a 12,500 sf, 2-floor class K1 building where NYS licenses the CVS at 14,500 sf, 100.0% of the building's 12,500 sf (share capped at 100%). The nearest other CVS is 0.268 mi away, outside the 0.25-mi overlap radius, and any exit would land on a single private owner; lease expiry is not public. |
| 10 | Starbucks | 130 FIXTURE AVENUE | 1099020009 | MOCK_OFFLINE OWNER 27 LLC | 4,200 | PLUTO retailarea | 100.0% | 0.319 | 82.4 | MOCK_OFFLINE OWNER 27 LLC owns 130 FIXTURE AVENUE (BBL 1099020009), a 4,200 sf, 20-floor class K1 building where PLUTO records 4,200 sf of retail space, 100.0% of the building's 4,200 sf (share capped at 100%). The nearest other Starbucks is 0.319 mi away, outside the 0.25-mi overlap radius, and any exit would land on a single private owner; lease expiry is not public. |

One row per lot and one lot per owner; lots of the cited closures are excluded so Tier A and Tier B never overlap. Full columns, including the point split per component, are in `top_10_landlords.csv`.

## How the exposure score works (deterministic SQL in `pipeline.py`)

`score = 100 × (0.5·C + 0.25·K + 0.25·F)`, rounded to one decimal.

- **C, anchor concentration** = basis sq ft ÷ PLUTO `bldgarea`, capped at 1. Basis ladder: CVS uses NYS `square_footage`; otherwise PLUTO `retailarea` if > 0, else `comarea` if > 0, else an **estimated proxy** (2,000 sf for Starbucks; the median NYS sq ft of Manhattan CVS stores for a CVS with no square footage). The basis used is printed on every row.
- **K, spatial cannibalization** = min(1 ÷ miles to the nearest open same-brand store, 10) ÷ 10, so a sibling within a tenth of a mile scores the maximum.
- **F, private mid-market fit** = 1 − `bldgarea` ÷ 250,000: the smaller the building, the more one anchor matters to the owner's income.
- **Hygiene, applied before scoring:** condos (`bldgclass` R*, owner null, `UNAVAILABLE OWNER`, or owner containing CONDO) and institutional lots (`bldgarea` > 250,000 sf, PLUTO `ownertype` C/M/O, or a government, university, hospital or REIT keyword; the full list is `INSTITUTIONAL_KEYWORDS` in `pipeline.py`). Lots with no `bldgarea` cannot be scored and are skipped.

## Tools, APIs & data provenance

| Dataset | Endpoint | Catalog notes |
|---|---|---|
| NYC PLUTO (Primary Land Use Tax Lot Output) | https://data.cityofnewyork.us/resource/64uk-42ks.json |  |
| DOHMH New York City Restaurant Inspection Results | https://data.cityofnewyork.us/resource/43nn-pn8j.json | Data.gov lists it as last updated 2026-12-08. Only restaurants in an active status on the record date are included; violations cover up to three years before the latest inspection; 1900-01-01 marks establishments not yet inspected. |
| NYS Retail Food Stores | https://data.ny.gov/resource/9a8c-vfzj.json | Data.gov lists it as last updated 2026-10-14. |
| NYC GeoSearch v2 | https://geosearch.planninglabs.nyc/v2/search |  |

- **Latest Starbucks inspection in the pull:** 2026-05-20 00:00:00. DOHMH keeps only restaurants in active status, which is why it works as an open-store universe.
- **HTTP policy:** 0.2 s between calls, exponential backoff on 429/5xx, hard cap of 150 calls per run. Every request is in the `http_log` table; every live response is saved in `data/raw/` with its SHA-256.
- **Schema pre-flight:** field names are read from the live response headers before any query is built; see `logs/preflight_schema_mock.json`.
- **Libraries:** Python 3.13.18, duckdb 2.0.1, pandas 3.0.5, requests; no LLM APIs and no API keys.

## Corporate context (Layer 1, verified against the cited pages)

**Starbucks**

- 2025-09-25, Back to Starbucks restructuring: first North American closure wave: CEO Brian Niccol's letter says company-operated coffeehouses in North America will decline by about 1% in fiscal 2025 after openings and closures. About 900 non-retail partner roles eliminated, plus many open positions closed. The letter refers to "our Back to Starbucks plan". Starbucks expected nearly 18,300 total locations (company-operated and licensed) across the U.S. and Canada at fiscal year-end. NBC News reports the plan costs about $1 billion, disclosed in a securities filing. AP (Sept 24, 2026) recaps the 2025 wave as 627 stores closed in North America and Europe, with 900 non-retail employees laid off. [1] [2] [3] [4]
- 2026-09-24, Second North American closure wave (about 250 coffeehouses): COO Mike Grams' letter says Starbucks will close approximately 250 coffeehouses later that week. That is about 1% of more than 18,000 North America coffeehouses. Stated reasons: some locations cannot consistently deliver the intended customer and partner experience, or have no path to acceptable financial performance. AP: closures announced Thursday Sept 24, 2026; the company did not say which stores or how many are in the U.S. [5] [4]
- 2026-09-27, Store-level list: 7 Manhattan closures: The Sun Papers lists 25 NJ/PA/NY stores closing on or about Sunday Sept 27, 2026, part of the 250-store North American plan. 17 of those are in New York State; 7 are in Manhattan (addresses below, as printed). Tribeca Citizen (Sept 25, 2026) separately reports the West Broadway and Chambers store, in the base of the Frederick Hotel, closing the next day. [6] [7]

**CVS Health**

- 2026-11-04, Announced split into two public companies: CVS Pharmacy would hold more than 9,000 drugstores, nearly 1,000 MinuteClinic clinics and mail order, led by Prem Shah. The other company would hold Aetna (more than 26 million members), Caremark, Oak Street Health and Signify Health, led by David Joyner, temporarily under the CVS Health name. Separation expected to complete in the first half of 2028, pending regulatory approvals. Healthcare Dive notes the turnaround already cut $2 billion in costs and closed stores. [8] [9]
- 2025-06-03, Store rationalization: 271 closures planned for 2025: 271 stores to close in 2025, per CVS Health's 2024 Annual Report. Those come on top of 900 stores closed between November 2021 and December 2024. Part of a multi-year opportunity, identified in August 2024, to deliver $2 billion in savings. [10]
- 2026-03-31, Counter-signal: CVS returns to net openings: CVS plans approximately 60 store openings in 2026, after roughly 800 net closures across the preceding three years. [11]

Cited Manhattan closures (The Sun Papers [6]): 11 Penn Plaza, W. 32nd St., New York, NY 10001; 15 Carlisle St., New York, NY 10006; 50 Lexington Ave., New York, NY 10010; 99 Wall St., New York, NY 10005; 100 William St., New York, NY 10038; 125 Chambers St., New York, NY 10007; 125 St. Marks Place, New York, NY 10009.

## Known gaps & broker pushback prep

- **"When do these leases expire?"** I don't know, and nothing public tells us; this screen ranks exposure, not timing, so the first call to each owner is to learn the term.
- **"What about stores that closed after October?"** Tier A covers only the cited Sept 2026 wave, and DOHMH drops closed restaurants on its own schedule, so a later closure can still look open here.
- **"Who is actually behind these LLCs?"** PLUTO shows the deed owner, and single-purpose LLCs hide the beneficial owner; ACRIS deed signatories and NYS DOS filings are the next step.
- **"Is PLUTO's retail area accurate?"** It is the city's estimate and can lag renovations, which is why every row prints its exposure basis and proxies are labeled as estimates.
- **"Why drop condos?"** In a condo the retail unit is its own tax lot with its own owner, so the building's billing lot would point you at the wrong person.
- **"Why drop towers, REITs and institutions?"** One coffee bar or drugstore is a rounding error in their income, and they rarely sell on anchor news.
- **"Isn't CVS opening stores again?"** Yes, CVS plans about 60 openings in 2026 [11]; the risk here is the pharmacy chain's footprint under a standalone balance sheet after the split, not a confirmed closure list.
- **"Seven closures is a tiny sample."** Agreed, which is why the sanity check reports a permutation p-value instead of a headline.
- **"Starbucks licensed counters?"** DOHMH includes licensed stores in hotels, stores and campuses, where the landlord's lease is with the host, not Starbucks.
- **"Straight-line distance?"** Yes, Haversine miles, not walking time, so an avenue block and a street block count the same.

## Open questions

- **Live data not yet pulled in this file.** Run `./run_live.sh`; if any endpoint errors, the exact error lands in `pipeline_runs` and `http_log`.
- **Cloud environment:** the build session ran on the Default environment, which blocks the NYC/NY hosts; the project now uses "Real-Estate Sourcing: Franchise Vertical", which allows them.
- **Web research:** search and page fetches worked, so every corporate fact above has a URL; one candidate source (qncnews.com) refused automated fetches and is not cited.
- **Closures in DOHMH:** 2 of the 7 cited closures still matched a DOHMH record; matches are listed in the `closure_matches` table and removed from the open universe.

## 60-second Loom walkthrough (open `report.html` in Chrome)

- **Step one, Pipeline Health (about 15 s):** "Every stage is logged with row counts, match rates and timings, and condos, towers and institutions are stripped out before anything is ranked."
- **Step two, Tier A then Tier B (about 30 s):** "These are the private landlords whose Starbucks went dark in September, and these are the owners with the most to lose if Starbucks or CVS leaves next." Read one risk brief aloud.
- **Step three, Caveats (about 15 s):** "I don't have lease expirations, and here is what the closure data says about cannibalization; this is a one-to-many origination screen, not a valuation."

## Bibliography

1. https://about.starbucks.com/press/2025/message-from-brian-an-important-update/
2. https://www.sec.gov/Archives/edgar/data/829224/000082922425000067/exhibit991.htm
3. https://www.nbcnews.com/business/consumer/starbucks-layoffs-store-closures-rcna233647
4. https://www.pbs.org/newshour/economy/starbucks-to-shutter-250-stores-in-north-america-a-year-after-big-wave-of-closings
5. https://about.starbucks.com/?p=292261
6. https://thesunpapers.com/2026/09/27/starbucks-to-permanently-close-25-stores-across-new-jersey-pennsylvania-and-new/
7. https://tribecacitizen.com/2026/09/25/starbucks-at-west-broadway-and-chambers-will-close-tomorrow/
8. https://www.forbes.com/sites/brucejapsen/2026/11/04/cvs-health-to-split-into-two-companies-separating-benefits-from-drugstores/
9. https://www.healthcaredive.com/news/cvs-split-two-companies-strategic-about-face/873660/
10. https://www.retailtouchpoints.com/news/cvs-plans-to-close-271-stores-in-2025-as-part-of-multi-year-savings-plan/152134/
11. https://finance.yahoo.com/sectors/healthcare/articles/cvs-plans-roughly-60-store-092334180.html
12. https://data.cityofnewyork.us/resource/64uk-42ks.json
13. https://data.cityofnewyork.us/resource/43nn-pn8j.json
14. https://catalog.data.gov/dataset/dohmh-new-york-city-restaurant-inspection-results
15. https://data.ny.gov/resource/9a8c-vfzj.json
16. https://catalog.data.gov/dataset/retail-food-stores
17. https://geosearch.planninglabs.nyc/v2/search
18. https://labs-geosearch-docs.netlify.app/docs

## verify.py output (exact)

<!-- VERIFY_OUTPUT_START -->
```
verify.py :: run mock-20261214T044702Z :: mode=mock  (MOCK_OFFLINE: synthetic fixture, NOT real data)

# 1 pipeline_runs health
[PASS] stage ingest_dohmh   logged :: status=ok duration_ms=35.5 match=89.8% null=10.2% in=122 out=49
[PASS] stage ingest_nys_cvs logged :: status=ok duration_ms=8.9 match=96.77% null=6.67% in=31 out=30
[PASS] stage geosearch_bbl  logged :: status=ok duration_ms=49.4 match=90.48% null=4.76% in=42 out=38
[PASS] stage pluto_join     logged :: status=ok duration_ms=15.8 match=98.72% null=1.3% in=78 out=77
[PASS] stage filter_hygiene logged :: status=ok duration_ms=24.9 match=87.01% null=0.0% in=77 out=67
[PASS] stage score_and_rank logged :: status=ok duration_ms=54.2 match=97.1% null=0.0% in=69 out=67
[PASS] stage preflight      logged :: status=ok duration_ms=8.6 match=100.0% null=0.0% in=4 out=4
[PASS] stage sanity_check   logged :: status=ok duration_ms=77.5 match=98.15% null=1.85% in=54 out=53

# 2 unique Manhattan BBLs per chain
[PASS] SBUX BBLs are all synthetic fixture lots (mock run) :: 52/52
[PASS] SBUX unique 10-digit Manhattan BBLs >= 15 :: 52 resolved (MOCK_OFFLINE)
[PASS] CVS BBLs are all synthetic fixture lots (mock run) :: 28/28
[PASS] CVS unique 10-digit Manhattan BBLs >= 15 :: 28 resolved (MOCK_OFFLINE)

# 3 Tier B hygiene
[PASS] Tier B has rows :: 10 rows
[PASS] zero null owner names
[PASS] zero UNAVAILABLE OWNER
[PASS] zero condo classes (R*)
[PASS] zero bldgarea > 250,000
[PASS] zero institutional/REIT keyword owners

# 4 Tier B uniqueness and Tier A/B separation
[PASS] zero duplicate BBLs in Tier B :: 10 rows, 10 unique
[PASS] zero duplicate owners in Tier B
[PASS] zero overlap Tier B vs Tier A :: Tier A rows=5
[PASS] zero overlap Tier B vs any cited closure lot

# 5 sanity check, recomputed independently (Haversine in SQL vs Python in pipeline.py)
[PASS] per-store nearest-sibling distances match :: 53 stores, max |diff| = 3.65e-13 mi
[PASS] medians/means match the sanity_check table
    closed Sept 2026: n=7  median=0.123 mi  mean=0.113 mi
    open           : n=46  median=0.150 mi  mean=0.161 mi
    verdict        : Closed stores sat CLOSER to a sibling than open stores (median 0.123 vs 0.150 mi); one-sided permutation p=0.303

# 6 MORNING_BRIEF.md traceability
[PASS] every brief_metrics value re-derives from its stored SQL :: 45 metrics
[PASS] every URL in the brief is a cited source or a data endpoint :: 18 URLs; unknown: []
[PASS] every cited source appears in the brief :: missing: []
[PASS] Tier A table rows (BBL, owner, score, brief) equal tier_a_out :: 5 rows
[PASS] Tier B table rows (rank, BBL, owner, score, brief) equal tier_b_out :: 10 rows
[PASS] top_10_landlords.csv matches tier_b_out :: 10 rows
[PASS] tier_a_closed_landlords.csv matches tier_a_out :: 5 rows
[PASS] every number in every risk brief comes from its own row
[PASS] every number in the brief traces to DuckDB, a cited source, or a named spec constant :: 452 numeric tokens checked

RESULT: ALL CHECKS PASSED
```
<!-- VERIFY_OUTPUT_END -->
