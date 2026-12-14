# MORNING BRIEF: Retail Anchor Distress Radar (Manhattan, Starbucks + CVS)

> **LIVE PUBLIC DATA.** Pulled from NYC Open Data, data.ny.gov and NYC GeoSearch (fetched 2026-12-14T04:41:28+00:00 to 2026-12-14T04:44:16+00:00 UTC). This build ran in `replay` mode: 0 HTTP calls this run, 77 responses read from the saved pull in `data/raw/` (each checked against its SHA-256 in `data/raw/index.tsv`).

Generated 2026-12-14T05:09:20+00:00 UTC · run `replay-20261214T050920Z` · mode **REPLAY**

## Executive summary

- **What succeeded:** all 8 of 8 pipeline stages finished and logged to `pipeline_runs`. Starbucks: 1,125 DOHMH inspection rows collapsed to 154 unique stores (148 still open after removing the cited closures). CVS: 55 NYS retail-food licenses. Unique Manhattan BBLs resolved: **147 Starbucks, 53 CVS**. The corporate context is verified against primary sources (Starbucks' own letters, AP, Forbes, Healthcare Dive) and cited below.
- **What adapted:** the first build session's cloud environment refused the NYC/NY hosts (HTTP 403 at its proxy), so a second session on the project's Franchise Vertical environment made the live pull, and this brief was rebuilt from that saved pull with zero network calls. GeoSearch scored its *fallback* matches 0.8, so the spec's confidence ≥ 0.8 gate cannot tell a right fallback from a wrong one; a fallback now also needs the query's house number and street. GeoSearch accepted 59 of 68 lookups (23 exact, 36 address-checked fallbacks); 5 fallbacks that passed the confidence gate but named a different address were rejected (see Data quality notes).
- **Exclusions before ranking:** of 194 store lots found in PLUTO, **59 condo lots** (60 store rows) and **70 institutional, tax-exempt or mega-tower lots** (72 store rows) were removed; **65 private lots** remained.
- **Sanity check:** Closed stores sat CLOSER to a sibling than open stores (median 0.127 vs 0.138 mi); **not statistically significant** (one-sided permutation p = 0.358).
- **Leads:** Tier A has 3 private landlords of the 7 cited Sept 2026 closures (4 more were excluded, with reasons). Tier B ranks the top 10 open-store landlords (6 Starbucks, 4 CVS).
- **Read before quoting a rank:** 6 of the 10 Tier B shares are building-level PLUTO figures (the building's whole retail or commercial area), not the store's own space. 1 Tier B row uses PLUTO `comarea` because `retailarea` is 0; if that step is replaced by the 2,000 sf proxy, 9 of the 10 stay in the top 10 and rank 1 (325 WEST 49 STREET) falls to #17.

## Empirical sanity check: did the Sept 2026 closures sit closer to a sibling?

**Closed stores sat CLOSER to a sibling than open stores (median 0.127 vs 0.138 mi).** Directionally yes, but not convincingly: with only 7 closures, a random draw of 7 stores matches or beats that median with probability 0.358. Treat the cannibalization weight as a hypothesis, not a validated predictor, and say so if Bob asks.

| Group (pre-closure network) | Stores | Median nearest sibling (mi) | Mean (mi) | Share within 0.25 mi |
|---|---|---|---|---|
| Closed Sept 2026 (cited) | 7 | 0.127 | 0.175 | 85.7% |
| Open Manhattan Starbucks | 143 | 0.138 | 0.179 | 81.8% |

Method: Haversine distance from each store to the nearest other Manhattan Starbucks in the network as it stood before the closures (open stores plus the cited closures). One-sided permutation test, 20,000 draws, fixed seed 42, so the result is reproducible. 5 open stores have no usable location and are left out. For this test only, C2 is placed at GeoSearch's nearby point (13 CARLISLE STREET), because the cited address matched no lot.

## Tier A: immediate dark-space leads (Starbucks closed Sept 2026, private landlords)

| Closed store (as reported) | BBL | Owner (PLUTO) | Bldg class | Bldg sq ft | Exposure basis | Share of bldg | Nearest sibling before closure (mi) | Score | Risk brief |
|---|---|---|---|---|---|---|---|---|---|
| 125 Chambers St., New York, NY 10007 | 1001450012 | 95 WEST BROADWAY HOLDINGS LLC | H2 | 53,039 | PLUTO retailarea (building) | 11.5% | 0.154 | 41.7 | 95 WEST BROADWAY HOLDINGS LLC owns 125 CHAMBERS STREET (BBL 1001450012), a 53,039 sf, 7-floor full-service hotel (class H2; Tribeca Citizen puts the store in the base of the Frederick Hotel), where PLUTO counts 6,075 sf of retail, 11.5% of the building. The Starbucks closed in the Sept 2026 wave while its nearest sibling sat 0.154 mi away at 110 CHURCH STREET, so the first question for the owner is whether the space has been re-let or is still dark. |
| 125 St. Marks Place, New York, NY 10009 | 1004360034 | AVENUE A SCHNEIDER PARTNERS, LLC | C7 | 22,216 | PLUTO retailarea (building) | 20.1% | 0.445 | 38.5 | AVENUE A SCHNEIDER PARTNERS, LLC owns 131 AVENUE A (BBL 1004360034), a 22,216 sf, 6-floor walk-up with 30 apartments and stores (class C7) on the corner lot that held the Starbucks at 125 St. Marks Place, which closed in the Sept 2026 wave. Retail is 4,468 sf, 20.1% of the building, and the nearest other Starbucks was 0.445 mi away at 286 1 AVENUE, so a nearby sibling does not explain this closure; ask whether the space is re-let or still dark. |
| 50 Lexington Ave., New York, NY 10010 | 1008800019 | LEXINGTON TENANT CORP | D4 | 150,340 | PLUTO retailarea (building) | 5.3% | 0.122 | 33.1 | LEXINGTON TENANT CORP owns 50 LEXINGTON AVENUE (BBL 1008800019), a 150,340 sf, 26-floor elevator co-op (class D4) with 185 apartments, so the landlord of the closed Starbucks is the co-op corporation and its board, not an investor. PLUTO counts 8,000 sf of retail, 5.3% of the building, and the nearest other Starbucks was 0.122 mi away at 304 PARK AVENUE SOUTH; ask the board whether the space is re-let and how it plans to replace that rent. |

Excluded from Tier A (kept for transparency):

| Closed store (as reported) | BBL | Owner (PLUTO) | Reason |
|---|---|---|---|
| 11 Penn Plaza, W. 32nd St., New York, NY 10001 | 1008070001 | VORNADO ELEVEN PENN PLAZA OWNER LLC | institutional: bldgarea > 250,000 sf (mega-tower) |
| 15 Carlisle St., New York, NY 10006 | n/a | n/a | no lot accepted: GeoSearch's fallback match was 13 CARLISLE STREET, not the cited 15 Carlisle St; that lot (BBL 1000537502, 123 WASHINGTON LLC) would be excluded anyway as a condo (bldgclass RM); its map point is still used in the distance test |
| 99 Wall St., New York, NY 10005 | 1000337501 | 99 WALL CONDOMINIUM | condo: bldgclass RM |
| 100 William St., New York, NY 10038 | 1000680036 | WPJG LLC | institutional: bldgarea > 250,000 sf (mega-tower) |

## Tier B: top 10 exposed open-store landlords

| Rank | Chain | Store address (lot address) | BBL | Owner (PLUTO) | Bldg sq ft | Exposure basis | Share of bldg | Nearest sibling (mi) | Score | Risk brief |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Starbucks | 325 WEST 49 STREET (lot address 313 WEST 49 STREET) | 1010400050 | NEW YORK COMMUNICATIONS CENTER ASSOCIATE S L.P. | 62,104 | PLUTO comarea (building; retailarea 0) | 100.0% | 0.105 | 92.7 | NEW YORK COMMUNICATIONS CENTER ASSOCIATE S L.P. owns 313 WEST 49 STREET (BBL 1010400050), a 62,104 sf, 2-floor multiplex picture theatre (class J8) that houses the Starbucks at 325 WEST 49 STREET, and because PLUTO records no retail area there, the specified fallback counts all 62,104 sf of commercial space (100%), which overstates one coffee shop's weight. The nearest other Starbucks is 0.105 mi away at 770 8 AVENUE, but with a 2,000 sf proxy this lot scores 44.3 and drops to rank 17, so treat it as a verify-first lead, not the headline. |
| 2 | Starbucks | 1530 BROADWAY (lot address 1514 BROADWAY) | 1009970001 | 44-45 BROADWAY REALTY CO | 119,000 | PLUTO retailarea (building) | 95.8% | 0.045 | 86.0 | 44-45 BROADWAY REALTY CO owns 1514 BROADWAY (BBL 1009970001), a 119,000 sf, 4-floor multi-story retail building (class K2) that houses the Starbucks at 1530 BROADWAY, and PLUTO counts 114,000 sf of it as retail (95.8%), so this owner lives on retail rent even though Starbucks' own slice is not public. Another Starbucks sits only 0.045 mi away at 1535 BROADWAY, the kind of overlap the closure test looks for, although the Sept 2026 closures do not yet prove that overlap predicts a closing. |
| 3 | Starbucks | 28 WEST 48 STREET | 1012630054 | 28 WEST 48 LLC | 8,856 | PLUTO retailarea (building) | 59.8% | 0.077 | 79.0 | 28 WEST 48 LLC owns 28 WEST 48 STREET (BBL 1012630054), an 8,856 sf, 5-floor mainly retail building (class K4) with 4 apartments, where PLUTO counts 5,292 sf of retail (59.8%), so an address-named LLC leans heavily on retail rent. The nearest other Starbucks is 0.077 mi away at 30 ROCKEFELLER PLAZA, well inside the 0.25 mi radius, and lease expiry is not public. |
| 4 | CVS | 81 8TH AVE | 1007380033 | CENTRAL RUG & CARPETMART | 22,274 | NYS square_footage (store) | 89.8% | 0.368 | 74.5 | CENTRAL RUG & CARPETMART owns 81 8 AVENUE (BBL 1007380033), a 22,274 sf, 3-floor multi-story retail building (class K2), and NYS licenses the CVS there at 20,000 sf, 89.8% of the building, so this owner's income is effectively one CVS lease. The nearest other CVS is 0.368 mi away at 475 6TH AVENUE, so overlap is not the issue; the exposure is concentration while CVS splits its pharmacy business into a separate company, and lease expiry is not public. |
| 5 | CVS | 130 DYCKMAN ST | 1021740050 | DYCKMAN SHERMAN REALTY, LLC | 18,907 | NYS square_footage (store) | 100.0% | 2.820 | 74.0 | DYCKMAN SHERMAN REALTY, LLC owns 130 DYCKMAN STREET (BBL 1021740050), an 18,907 sf one-story retail building (class K1), and NYS licenses the CVS there at 20,000 sf, a rounded figure larger than PLUTO's building area, so the share is capped at 100% and the CVS is effectively the whole building. The nearest other CVS in this data is 2.820 mi away at 3536 BROADWAY, so this is pure single-tenant concentration rather than overlap, and lease expiry is not public. |
| 6 | Starbucks | 684 6 AVENUE | 1008230083 | JP REAL ESTATE GROUP LIMITED | 3,421 | PLUTO retailarea (building) | 67.8% | 0.165 | 73.7 | JP REAL ESTATE GROUP LIMITED owns 684 AVENUE OF THE AMERICAS (BBL 1008230083), a 3,421 sf, 3-floor mainly retail building (class K4) with 2,321 sf of retail (67.8%), so retail rent carries much of this small building's income. The nearest other Starbucks is 0.165 mi away at 14 WEST 23 STREET, inside the 0.25 mi radius, and lease expiry is not public. |
| 7 | CVS | 2833 BROADWAY (lot address 2835 BROADWAY) | 1018930050 | 2833-2839 BROADWAY LLC | 8,680 | NYS square_footage (store) | 57.6% | 0.375 | 59.6 | 2833-2839 BROADWAY LLC owns 2835 BROADWAY (BBL 1018930050), an 8,680 sf one-story retail building (class K1) that houses the CVS at 2833 BROADWAY, which NYS licenses at 5,000 sf, 57.6% of the building. The nearest other CVS is 0.375 mi away at 2686 BROADWAY, outside the 0.25 mi radius, so any risk comes from CVS's own store reviews rather than overlap; lease expiry is not public. |
| 8 | CVS | 75 CHRISTOPHER ST (lot address 226 WEST 4 STREET) | 1006190074 | HI REST REALTY CO. | 22,240 | EST: median Manhattan CVS sq ft (proxy) | 34.8% | 0.188 | 53.5 | HI REST REALTY CO. owns 226 WEST 4 STREET (BBL 1006190074), a 22,240 sf, 2-floor multi-story retail building (class K2) that PLUTO counts as all retail and that houses the CVS at 75 CHRISTOPHER ST. NYS gives no square footage for this CVS, so the score uses the Manhattan median of 7,750 sf (an estimated 34.8%), and with the nearest other CVS 0.188 mi away at 360 6TH AVE, inside the 0.25 mi radius, this is an overlap lead; lease expiry is not public. |
| 9 | Starbucks | 373 5 AVENUE | 1008650001 | 373 5TH AVE HOLDING LLC | 21,955 | PLUTO retailarea (building) | 10.5% | 0.073 | 53.0 | 373 5TH AVE HOLDING LLC owns 373 5 AVENUE (BBL 1008650001), a 21,955 sf, 8-floor limited-service hotel (class H3) with 2,300 sf of retail (10.5%), so the Starbucks is a small slice of a hotel asset. Another Starbucks is 0.073 mi away at 350 5 AVENUE, inside the 0.25 mi radius, which is what lifts this lot into the ranking; lease expiry is not public. |
| 10 | Starbucks | 180 WEST BROADWAY (lot address 176 WEST BROADWAY) | 1001790032 | EPIC LEONARD LP | 52,930 | PLUTO retailarea (building) | 8.1% | 0.012 | 48.8 | EPIC LEONARD LP owns 176 WEST BROADWAY (BBL 1001790032), a 52,930 sf, 10-floor elevator apartment building with stores (class D6) whose 4,300 sf of retail (8.1%) includes the Starbucks at 180 WEST BROADWAY. Another Starbucks is listed 0.012 mi away at 185 WEST BROADWAY, essentially across the street, which maxes out the overlap score, though the Sept 2026 closures do not yet prove that overlap predicts a closing; lease expiry is not public. |

One row per lot and one lot per owner; lots of the cited closures are excluded so Tier A and Tier B never overlap. `top_10_landlords.csv` adds the point split per component, the PLUTO class, `basis_level` (store, building or proxy) and `rank_if_comarea_replaced_by_proxy`.

## How the exposure score works (deterministic SQL in `pipeline.py`)

`score = 100 × (0.5·C + 0.25·K + 0.25·F)`, rounded to one decimal.

- **C, anchor concentration** = basis sq ft ÷ PLUTO `bldgarea`, capped at 1. **CVS:** NYS `square_footage` (the store's own licensed area); 11 of 55 CVS licenses have none, and those use the Manhattan CVS median of 7,750 sf, labeled `EST`. **Starbucks (as specified):** PLUTO `retailarea` if > 0, else `comarea` if > 0, else a 2,000 sf proxy labeled `EST`. PLUTO areas describe the whole building, so for Starbucks C measures how retail-heavy the building is, not the store's own share.
- **K, spatial cannibalization** = min(1 ÷ miles to the nearest open same-brand store, 10) ÷ 10, so a sibling within a tenth of a mile scores the maximum.
- **F, private mid-market fit** = 1 − `bldgarea` ÷ 250,000: the smaller the building, the more one anchor matters to the owner's income.
- **Hygiene, applied before scoring:** condos (`bldgclass` R*, owner null, `UNAVAILABLE OWNER`, or owner containing CONDO) and institutional lots (`bldgarea` > 250,000 sf, PLUTO `ownertype` C/M/O (public) or X (fully tax-exempt: 3 lots here), or a government, university, hospital or REIT keyword; the full list is `INSTITUTIONAL_KEYWORDS` in `pipeline.py`). Co-ops stay in: the co-op corporation owns and leases the retail space. Lots with no `bldgarea` cannot be scored and are skipped.

## Data quality notes

- **GeoSearch lookups not used.** GeoSearch v2 labels each match `exact` or `fallback`; in this pull exact matches carried confidence 1 and fallbacks 0.8. A fallback is accepted only when its house number and street equal the query's (after normalizing abbreviations, ordinal suffixes and aliases such as B'WAY for BROADWAY). The rejected lookups:

| Chain | Store | Query sent | GeoSearch returned | Reason | Handling |
|---|---|---|---|---|---|
| Starbucks (closed) | C2 | 15 Carlisle St | 13 CARLISLE STREET | fallback_address_mismatch | no lot; nearby point used for distances only |
| Starbucks | 40909205 | 0 GRAND CENTRAL STATION TERMINAL | no match | no_features | no lot; no location, so left out of distances |
| Starbucks | 41600160 | 11011109 AVENUE OF THE AMERICAS | 64 AVENUE OF THE AMERICAS | fallback_address_mismatch | no lot; no location, so left out of distances |
| Starbucks | 41642422 | 49 1/2 1 AVENUE | 2033 1/2 1 AVENUE | fallback_address_mismatch | no lot; no location, so left out of distances |
| Starbucks | 50104174 | 240 E GREENWICH ST | 240 GREENWICH STREET | fallback_address_mismatch | no lot; location from DOHMH lat/lon |
| Starbucks | 50118707 |  TERMINAL C LEVEL 2 CONCOURSE E | CON ED EAST SETTLING POND 2 (Queens) | not_manhattan | no lot; no location, so left out of distances |
| Starbucks | 50160505 | 0 JFK INTERNATIONAL AIRPORT | JFK INTERNATIONAL AIRPORT (Queens) | not_manhattan | no lot; no location, so left out of distances |
| CVS | 625182 | 215 PARK AVE S## | 215 PARK AVENUE (Brooklyn) | not_manhattan | no lot; location from NYS georeference |
| CVS | 629236 | 300 PARK AVE SOUTH### | 300 PARK AVENUE | fallback_address_mismatch | no lot; location from NYS georeference |

- **DOHMH quirks.** 2 Starbucks filed under boro Manhattan geocoded to another borough (see the table above), and 5 open stores have no usable location at all; they stay out of the distance test and the rankings.
- **NYS square footage** is rounded (42 of 44 reported values are multiples of 500 sf; the most common are 8,000, 4,000, 5,000) and missing for 11 of 55 CVS licenses. 1 Tier B store reports more square feet than PLUTO's whole building, so the share is capped at 100%.
- **Owner names** are shown with runs of spaces collapsed and trailing commas dropped; PLUTO's exact string is kept in `pluto_lots.ownername_raw`. PLUTO was also queried for the 5 lots that rejected fallbacks pointed at (203 BBLs queried, 199 lots returned) so each rejection can be audited; those lots never enter the rankings.

## Tools, APIs & data provenance

| Dataset | Endpoint | Docs / catalog | Notes |
|---|---|---|---|
| NYC PLUTO (Primary Land Use Tax Lot Output) | https://data.cityofnewyork.us/resource/64uk-42ks.json | https://s-media.nyc.gov/agencies/dcp/assets/files/pdf/data-tools/bytes/PLUTODD.pdf | PLUTO data dictionary (the fetched copy is labeled May 2023): OwnerType X is fully tax-exempt property (government, public authority or exempt institution) and a blank OwnerType is unknown, usually private; RetailArea and ComArea are estimates for the whole structure, and a RetailArea of zero can mean not available or not applicable. |
| DOHMH New York City Restaurant Inspection Results | https://data.cityofnewyork.us/resource/43nn-pn8j.json | https://catalog.data.gov/dataset/dohmh-new-york-city-restaurant-inspection-results | Data.gov lists it as last updated 2026-12-08. Only restaurants in an active status on the record date are included; violations cover up to three years before the latest inspection; 1900-01-01 marks establishments not yet inspected. |
| NYS Retail Food Stores | https://data.ny.gov/resource/9a8c-vfzj.json | https://catalog.data.gov/dataset/retail-food-stores | Data.gov lists it as last updated 2026-10-14. |
| NYC GeoSearch v2 | https://geosearch.planninglabs.nyc/v2/search | https://labs-geosearch-docs.netlify.app/docs | In the 2026-12-14 pull every match_type=exact result carried confidence 1 and every fallback result 0.8, so the pipeline adds a house-number and street check to the confidence gate. |
| NYC DOF building classification codes | reference only | https://www.nyc.gov/assets/finance/jump/hlpbldgcode.html | Reference for PLUTO bldgclass codes, e.g. J8 multiplex picture theatre, D4 elevator cooperative, H2 full service hotel, K1 one-story retail building, K2 multi-story retail building. |

- **Latest Starbucks inspection in the pull:** 2026-12-09. DOHMH keeps only restaurants in active status, which is why it works as an open-store universe.
- **HTTP policy:** 0.2 s between calls, exponential backoff on 429/5xx, hard cap of 150 calls per run. Every request is in the `http_log` table; every live response is saved in `data/raw/` with its SHA-256.
- **Schema pre-flight:** field names are read from the live response headers before any query is built; see `logs/preflight_schema_live.json` (PLUTO's ZIP field is `zipcode`, and its `bbl` is number-typed).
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
- **"Is that the store's share or the building's?"** For CVS it is the store's licensed square footage; for Starbucks it is the building's retail share from PLUTO, which is what the spec asked for and is labeled on every row.
- **"Why is that lot your number one?"** Because PLUTO gives it no retail area, so the specified fallback counts all of its commercial space; with a 2,000 sf proxy rank 1 (325 WEST 49 STREET) falls to #17, while 9 of the 10 stay in the top 10.
- **"Why drop condos?"** In a condo the retail unit is its own tax lot with its own owner, so the building's billing lot would point you at the wrong person.
- **"Why drop towers, REITs, institutions and tax-exempt owners?"** One coffee bar or drugstore is a rounding error in their income, and they rarely sell on anchor news.
- **"Isn't CVS opening stores again?"** Yes, CVS plans about 60 openings in 2026 [11]; the risk here is the pharmacy chain's footprint under a standalone balance sheet after the split, not a confirmed closure list.
- **"Seven closures is a tiny sample."** Agreed, which is why the sanity check reports a permutation p-value instead of a headline, and this one is not significant.
- **"Starbucks licensed counters?"** DOHMH includes licensed stores in hotels, stores and campuses, where the landlord's lease is with the host, not Starbucks.
- **"Straight-line distance?"** Yes, Haversine miles, not walking time, so an avenue block and a street block count the same.

## Open questions

- **Cloud environment:** the first build session ran on the Default environment, which blocks the NYC/NY hosts; the project now uses "Real-Estate Sourcing: Franchise Vertical", which allows them. `./run_live.sh` re-pulls everything from a laptop in one command.
- **Web research:** search and page fetches worked, so every corporate fact above has a URL; one candidate source (qncnews.com) refused automated fetches and is not cited.
- **Closures in DOHMH:** 6 of the 7 cited closures still matched a DOHMH record; matches are listed in the `closure_matches` table and removed from the open universe.
- **Not verified on site:** whether any Tier A space has been re-let, and whether each Tier B store is still trading today beyond its DOHMH or NYS record.

## 60-second Loom walkthrough (open `report.html` in Chrome)

- **Step one, Pipeline Health (about 15 s):** "Every stage is logged with row counts, match rates and timings, and condos, towers and institutions are stripped out before anything is ranked."
- **Step two, Tier A then Tier B (about 30 s):** "These are the private landlords whose Starbucks went dark in September, and these are the owners with the most to lose if Starbucks or CVS leaves next." Read one risk brief aloud.
- **Step three, Caveats (about 15 s):** "I don't have lease expirations, the closure data does not prove cannibalization yet, and the Starbucks shares are building-level; this is a one-to-many origination screen, not a valuation."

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
13. https://s-media.nyc.gov/agencies/dcp/assets/files/pdf/data-tools/bytes/PLUTODD.pdf
14. https://data.cityofnewyork.us/resource/43nn-pn8j.json
15. https://catalog.data.gov/dataset/dohmh-new-york-city-restaurant-inspection-results
16. https://data.ny.gov/resource/9a8c-vfzj.json
17. https://catalog.data.gov/dataset/retail-food-stores
18. https://geosearch.planninglabs.nyc/v2/search
19. https://labs-geosearch-docs.netlify.app/docs
20. https://www.nyc.gov/assets/finance/jump/hlpbldgcode.html

## verify.py output (exact)

<!-- VERIFY_OUTPUT_START -->
```
verify.py :: run replay-20261214T050920Z :: mode=replay  (live public data)

# 1 pipeline_runs health
[PASS] stage ingest_dohmh   logged :: status=ok duration_ms=46.8 match=96.1% null=3.9% in=1125 out=154
[PASS] stage ingest_nys_cvs logged :: status=ok duration_ms=8.3 match=100.0% null=20.0% in=55 out=55
[PASS] stage geosearch_bbl  logged :: status=ok duration_ms=66.2 match=86.76% null=4.29% in=68 out=59
[PASS] stage pluto_join     logged :: status=ok duration_ms=22.7 match=98.03% null=0.0% in=203 out=199
[PASS] stage filter_hygiene logged :: status=ok duration_ms=26.2 match=33.51% null=0.0% in=194 out=65
[PASS] stage score_and_rank logged :: status=ok duration_ms=113.4 match=100.0% null=0.0% in=65 out=65
[PASS] stage preflight      logged :: status=ok duration_ms=18.5 match=100.0% null=0.0% in=4 out=4
[PASS] stage sanity_check   logged :: status=ok duration_ms=69.7 match=96.77% null=3.23% in=155 out=150

# 2 unique Manhattan BBLs per chain
[PASS] SBUX BBLs contain no synthetic fixture lots (live run) :: 0 synthetic
[PASS] SBUX unique 10-digit Manhattan BBLs >= 15 :: 147 resolved
[PASS] CVS BBLs contain no synthetic fixture lots (live run) :: 0 synthetic
[PASS] CVS unique 10-digit Manhattan BBLs >= 15 :: 53 resolved
[PASS] every accepted geocode is exact, or a fallback whose house number and street equal the query :: 59 accepted, 0 violations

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
[PASS] zero overlap Tier B vs Tier A :: Tier A rows=3
[PASS] zero overlap Tier B vs any cited closure lot

# 5 sanity check, recomputed independently (Haversine in SQL vs Python in pipeline.py)
[PASS] per-store nearest-sibling distances match :: 150 stores, max |diff| = 3.33e-13 mi
[PASS] medians/means match the sanity_check table
    closed Sept 2026: n=7  median=0.127 mi  mean=0.175 mi
    open           : n=143  median=0.138 mi  mean=0.179 mi
    verdict        : Closed stores sat CLOSER to a sibling than open stores (median 0.127 vs 0.138 mi); one-sided permutation p=0.358

# 6 MORNING_BRIEF.md traceability
[PASS] every brief_metrics value re-derives from its stored SQL :: 65 metrics
[PASS] every URL in the brief is a cited source or a data endpoint :: 20 URLs; unknown: []
[PASS] every cited source appears in the brief :: missing: []
[PASS] Tier A table rows (BBL, owner, score, brief) equal tier_a_out :: 3 rows
[PASS] Tier B table rows (rank, BBL, owner, score, brief) equal tier_b_out :: 10 rows
[PASS] top_10_landlords.csv matches tier_b_out :: 10 rows
[PASS] tier_a_closed_landlords.csv matches tier_a_out :: 3 rows
[PASS] every number in every risk brief comes from its own row
[PASS] every number in the brief traces to DuckDB, a cited source, or a named spec constant :: 554 numeric tokens checked

RESULT: ALL CHECKS PASSED
```
<!-- VERIFY_OUTPUT_END -->
