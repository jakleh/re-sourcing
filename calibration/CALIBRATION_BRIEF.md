# Point-in-Time Origination Calibration: Kill-Test Brief

Manhattan multifamily and mixed-use (building classes C, D, S) | sales recorded 2025-01-01 to 2026-10-31 | built 2026-12-14 from NYC Open Data | pre-registered in `PREREGISTRATION.md` before any feature was computed

## Verdict up front

**No axis passes the pre-registered kill-test (lift of at least 2.5x with p < 0.05 and 10 or more triggered buildings).** Building distress is the only primary signal with a positive association, and it is modest: 1.58x in the primary sample (p = 0.0610, WEAK / MIXED) and 1.35x on 437 held-out sales the analysis had never seen (p = 0.0241). Sponsor spillover and capital pressure fail as specified. The one sub-signal worth carrying forward is the 4-10 year financing vintage ("refinancing wall"): 1.83x in-sample and 1.40x held out (p = 0.0002), still well below the 2.5x bar. In plain terms, on sales the analysis had not seen, a flagged building was about 1.35-1.40 times as likely to sell as the average building, not 2.5 times. These signals can help order a call list; they do not by themselves find deals.

| Axis | Verdict | Lift (SOLD rate / UNSOLD rate) | Fisher p | Why |
|---|---|---|---|---|
| Axis A: Building Distress | **WEAK / MIXED** | 1.58x | 0.0610 | Positive but CI touches 1.0 in-sample; 1.35x (p = 0.0241) held out |
| Axis B1: Sponsor Cross-Portfolio Spillover | **FAIL (KILL)** | 0.48x | 0.0104 | Negative; testable on only 38 SOLD buildings, and biased by HPD keeping only current registrations (see caveats) |
| Axis B2: ACRIS Mortgage/Hold Pressure | **FAIL (KILL)** | 0.95x | 0.3139 | Long-hold half fires for 71.4% of buildings and points the wrong way; refinancing-wall half is positive (exploratory) |
| A + B Combined | **FAIL (KILL)** | 1.01x | 1.0000 | Inherits B1's bias and B2's breadth |

## Calibration results (pre-registered primary tests, then exploratory components)

Primary sample: 150 SOLD vs 200 matched UNSOLD. "linked" = buildings whose HPD registration is valid at T0 (38 SOLD, 184 UNSOLD). Lift = SOLD trigger rate / UNSOLD trigger rate (Katz 95% CI). Odds ratio with Woolf 95% CI. P(sale) = Bayes-adjusted annual sale probability for a triggered building at a 2.0% base rate.

| Trigger | Population (SOLD / UNSOLD) | SOLD rate | UNSOLD rate | Relative lift [95% CI] | Odds ratio [95% CI] | Fisher p | Holm p | P(sale) if triggered | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| Axis A: Building Distress | all 150 / 200 | 21.3% (32/150) | 13.5% (27/200) | 1.58x [0.99, 2.52] | 1.74 [0.99, 3.05] | 0.0610 | 0.1830 | 3.12% | **WEAK / MIXED** |
| Axis B1: Sponsor Cross-Portfolio Spillover | linked 38 / 184 | 21.1% (8/38) | 44.0% (81/184) | 0.48x [0.25, 0.90] | 0.34 [0.15, 0.78] | 0.0104 | 0.0415 | 0.97% | **FAIL (KILL)** |
| Axis B2: ACRIS Mortgage/Hold Pressure | all 150 / 200 | 80.7% (121/150) | 85.0% (170/200) | 0.95x [0.86, 1.05] | 0.74 [0.42, 1.29] | 0.3139 | 0.6277 | 1.90% | **FAIL (KILL)** |
| A + B Combined (B = B1 OR B2) | linked 38 / 184 | 13.2% (5/38) | 13.0% (24/184) | 1.01x [0.41, 2.48] | 1.01 [0.36, 2.84] | 1.0000 | 1.0000 | 2.02% | **FAIL (KILL)** |
| A component: ECB Class-1 / Stop Work >= 1 | all 150 / 200 | 4.0% (6/150) | 4.0% (8/200) | 1.00x [0.35, 2.82] | 1.00 [0.34, 2.95] | 1.0000 | n/a | 2.00% | **exploratory (no verdict)** |
| A component: ECB + DOB-hazard + HPD-C >= 3 | all 150 / 200 | 19.3% (29/150) | 11.5% (23/200) | 1.68x [1.01, 2.78] | 1.84 [1.02, 3.34] | 0.0485 | n/a | 3.32% | **exploratory (no verdict)** |
| A component: HPD Class C >= 1 | all 150 / 200 | 24.0% (36/150) | 18.5% (37/200) | 1.30x [0.86, 1.95] | 1.39 [0.83, 2.33] | 0.2325 | n/a | 2.58% | **exploratory (no verdict)** |
| B1 component: sibling distress | linked 38 / 184 | 21.1% (8/38) | 42.9% (79/184) | 0.49x [0.26, 0.93] | 0.35 [0.15, 0.82] | 0.0168 | n/a | 0.99% | **exploratory (no verdict)** |
| B1 component: sibling deed >= $1M | linked 38 / 184 | 7.9% (3/38) | 5.4% (10/184) | 1.45x [0.42, 5.03] | 1.49 [0.39, 5.70] | 0.4704 | n/a | 2.88% | **exploratory (no verdict)** |
| B2 component: refinancing wall (4-10 yr financing vintage) | all 150 / 200 | 36.7% (55/150) | 20.0% (40/200) | 1.83x [1.29, 2.60] | 2.32 [1.43, 3.74] | 0.0007 | n/a | 3.61% | **exploratory (no verdict)** |
| B2 variant: refinancing wall, MTGE-only (spec wording) | all 150 / 200 | 28.0% (42/150) | 15.5% (31/200) | 1.81x [1.20, 2.73] | 2.12 [1.26, 3.58] | 0.0052 | n/a | 3.56% | **exploratory (no verdict)** |
| B2 component: long hold (no deed >= $1M in 15 yrs) | all 150 / 200 | 63.3% (95/150) | 77.5% (155/200) | 0.82x [0.71, 0.94] | 0.50 [0.31, 0.80] | 0.0042 | n/a | 1.64% | **exploratory (no verdict)** |
| A AND B2 on all buildings | all 150 / 200 | 16.7% (25/150) | 8.0% (16/200) | 2.08x [1.15, 3.76] | 2.30 [1.18, 4.48] | 0.0179 | n/a | 4.08% | **exploratory (no verdict)** |

Bayes adjustment for case-control sampling (base rate pi = 0.02 per year): `P(sale | trigger) = r1*pi / (r1*pi + r0*(1 - pi))`, with r1 = SOLD trigger rate and r0 = UNSOLD trigger rate. Example, Axis A: 0.2133 x 0.02 / (0.2133 x 0.02 + 0.1350 x 0.98) = 3.12%, versus 1.82% for an untriggered building.

Rows below the four primary tests are exploratory: they carry no verdict and were not used to choose anything. Size-adjusted (Mantel-Haenszel, building-size terciles) odds ratio for Axis A: 2.14.

### Held-out replication (added after the primary verdicts; definitions unchanged)

The primary sample used 150 of the 587 eligible SOLD buildings. The other 437 were never examined; they were matched to 583 fresh controls with the same procedure and seed, and every trigger that does not need HPD links was re-run with the pre-registered definitions. This cannot change a verdict above. It shows which in-sample results hold up.

| Trigger | SOLD rate | UNSOLD rate | Lift [95% CI] | Fisher p | Same rule applied | In-sample lift | Same direction |
|---|---|---|---|---|---|---|---|
| Axis A: Building Distress | 22.4% (98/437) | 16.6% (97/583) | 1.35x [1.05, 1.73] | 0.0241 | FAIL (KILL) | 1.58x | yes |
| Axis B2: ACRIS Mortgage/Hold Pressure | 81.5% (356/437) | 83.7% (488/583) | 0.97x [0.92, 1.03] | 0.3580 | FAIL (KILL) | 0.95x | yes |
| A component: ECB Class-1 / Stop Work >= 1 | 7.8% (34/437) | 3.3% (19/583) | 2.39x [1.38, 4.13] | 0.0016 | WEAK / MIXED | 1.00x | no |
| A component: ECB + DOB-hazard + HPD-C >= 3 | 20.8% (91/437) | 15.3% (89/583) | 1.36x [1.05, 1.78] | 0.0249 | FAIL (KILL) | 1.68x | yes |
| A component: HPD Class C >= 1 | 27.7% (121/437) | 23.2% (135/583) | 1.20x [0.97, 1.48] | 0.1084 | FAIL (KILL) | 1.30x | yes |
| B2 component: refinancing wall (4-10 yr financing vintage) | 38.0% (166/437) | 27.1% (158/583) | 1.40x [1.17, 1.68] | 0.0002 | FAIL (KILL) | 1.83x | yes |
| B2 variant: refinancing wall, MTGE-only (spec wording) | 30.4% (133/437) | 23.2% (135/583) | 1.31x [1.07, 1.61] | 0.0097 | FAIL (KILL) | 1.81x | yes |
| B2 component: long hold (no deed >= $1M in 15 yrs) | 65.0% (284/437) | 73.4% (428/583) | 0.89x [0.81, 0.96] | 0.0047 | FAIL (KILL) | 0.82x | yes |
| A AND B2 on all buildings | 19.0% (83/437) | 12.5% (73/583) | 1.52x [1.14, 2.03] | 0.0049 | WEAK / MIXED | 2.08x | yes |

Effects shrink out of sample (the usual winner's-curse pattern): refinancing wall 1.83x -> 1.40x, Axis A 1.58x -> 1.35x. Long hold is negative in both samples: long-held buildings sell less, not more. ECB Class-1 / stop-work alone was flat in-sample (14 triggered) but 2.39x held out; treat that as a lead to test, not a finding.

## Entity resolution and fee-manager audit

- **Cohort build:** 6,798 Manhattan `DEED` documents of $3M-$30M -> 764 eligible C/D/K/O/S buildings after hygiene filters (funnel in `calibration.duckdb`, table `sold_hygiene_funnel`) -> 587 C/D/S -> 150 sampled with seed 42. Controls: 200 buildings matched on building class and ZIP (195 at that level), inside the SOLD size band (3,482-44,551 sq ft), with no arm's-length deed of $1M+ from 2024-07-01 to 2026-12-01, re-checked against each lot's full ACRIS history (0 failures).
- **Section-5 scope fallback applied:** HPD registration covers only 13.0% of the eligible store (K) and office (O) buildings, so the primary cohort is C/D/S, where HPD registration is required (3+ residential units).
- **HPD coverage:** 319 of 350 cohort buildings (91.1%) have an HPD registration.
- **Point-in-time check on SOLD registrations:** HPD publishes only each building's current registration. Of 135 registered SOLD buildings, 76 now list the buyer as owner (owner name equals the ACRIS grantee) and 21 more were re-registered after the sale. Only 38 still show the seller, so Axis B1 is tested on those 38 plus 184 registered UNSOLD buildings. Using the buyer's portfolio would have leaked post-sale information.
- **Sponsor clusters:** 379 distinct sponsor keys (HPD `HeadOfficer` person + business address, or `Agent` organization + business address; HPD's data has no `ManagingAgent` type, the managing agent is the `Agent` contact) on 207 linkage-valid buildings, 429 building-key links in all. A citywide search of HPD contacts sized each key's cluster; the median non-mega cluster has 3 buildings. 135 linked cohort buildings (16 SOLD, 119 UNSOLD) resolve to a multi-building sponsor.
- **Fee-manager guardrail:** 57 keys covering more than 50 buildings were quarantined in `high_cardinality_managers` and never used to link siblings (37 managing agents, 20 head officers). Largest: Concord Management Of Ny (285); Nieuw Amsterdam Property Management (264); Orsid Ny (227); Rose Property Mgmt Grp (179); Magdalena Kosz (175).

## Top 15 historical signal-triggered sales

The strongest primary signal by lift is Axis A. These are the SOLD buildings where it fired, ranked by violation count inside [T0-545d, T0-180d]. Lead time = days from the first and last counted filing to the closing date (T0). "Publicly credited to BKREA" means the address appears on one of the 13 bkrea.com pages fetched; it says nothing about whether BKREA knew of the deal.

| # | Address | BBL | Sale date | Price | Seller (ACRIS grantor) | Signals in window | Lead time (days) | Publicly credited to BKREA |
|---|---|---|---|---|---|---|---|---|
| 1 | 281 Wadsworth Avenue | 1021680001 | 2026-03-31 | $5,748,962 | 281/295 WADSWORTH ASSOCIATES, LLC | 41 HPD-C, 0 ECB, 0 hazardous | 215-545 | no |
| 2 | 639 West 207 Street | 1022420029 | 2026-03-31 | $4,163,919 | 207 REALTY LLC | 37 HPD-C, 1 ECB, 0 hazardous | 180-532 | no |
| 3 | 99 Marble Hill Avenue | 1022150326 | 2025-10-29 | $3,300,000 | NUSSBAUM REALTY COMPANY, LLC | 30 HPD-C, 3 ECB, 0 hazardous | 181-544 | no |
| 4 | 10 St Marks Place | 1004630014 | 2026-06-18 | $7,500,000 | 10 ST MARKS PLACE LLC | 15 HPD-C, 6 ECB, 4 hazardous | 224-479 | no |
| 5 | 412 West 148 Street | 1020620041 | 2026-03-31 | $8,809,735 | 402-412 WEST 148 LLC (deed covers 2 tax lots) | 21 HPD-C, 1 ECB, 0 hazardous | 200-525 | no |
| 6 | 125 Seaman Avenue | 1022400009 | 2025-08-14 | $6,300,000 | SEAMAN BAHMAN CAPITAL LLC | 15 HPD-C, 1 ECB, 0 hazardous | 252-353 | no |
| 7 | 135 Eldridge Street | 1004190066 | 2025-08-28 | $13,500,000 | ELDRIDGE ASSOCIATES LLC | 13 HPD-C, 0 ECB, 0 hazardous | 275-542 | no |
| 8 | 504 West 145 Street | 1020760038 | 2026-06-30 | $19,200,000 | HUDSON VIEW III ASSOCIATES, L.P. (HDFC party: affordable-housing recapitalization, not a typical brokered sale; deed covers 2 tax lots) | 11 HPD-C, 0 ECB, 0 hazardous | 194-533 | no |
| 9 | 579 Ft Washington Avenue | 1021790218 | 2026-08-27 | $6,650,000 | 579 REALTY CO. | 10 HPD-C, 0 ECB, 0 hazardous | 203-499 | no |
| 10 | 402 West 148 Street | 1020620037 | 2026-03-31 | $8,809,735 | 402-412 WEST 148 LLC (deed covers 2 tax lots) | 8 HPD-C, 1 ECB, 0 hazardous | 357-431 | no |
| 11 | 90 Nassau Street | 1000780043 | 2025-08-07 | $10,250,000 | 90 NASSAU STREET LLC | 0 HPD-C, 5 ECB, 2 hazardous | 184-533 | no |
| 12 | 458 West 51 Street | 1010600158 | 2025-01-21 | $4,234,275 | FRESB 2017-SB42 WEST 51ST STREET, LLC | 7 HPD-C, 0 ECB, 0 hazardous | 246-322 | no |
| 13 | 561 West 144 Street | 1020760005 | 2026-04-08 | $3,200,000 | PETER A. AXELROD (GSE party (FNMA/FHLMC): likely foreclosure-related transfer) | 7 HPD-C, 0 ECB, 0 hazardous | 314-442 | no |
| 14 | 62 7 Avenue | 1006180032 | 2025-07-23 | $10,000,000 | WAVERLY REAL ESTATE, LLC / WAVERLY REALTY CO. | 6 HPD-C, 0 ECB, 0 hazardous | 450-510 | no |
| 15 | 9 Central Park North | 1015940029 | 2026-05-28 | $6,350,000 | 9-11 REALTY ASSOCIATES, LLC | 6 HPD-C, 0 ECB, 0 hazardous | 444-444 | no |

Result: 0 of 20 publicly credited to BKREA; external broker attribution unverified. 9 of the 13 pages (all eight sales-record pages and the listings page) contain no deal addresses in their HTML because their deal lists load through third-party scripts, so only the press and success-stories pages could produce a match. The matcher does find BKREA's own 500 Columbus Avenue deal on https://bkrea.com/press, so a "no" here is a limit of public pages, not of the code. A "no" is never a missed lead: public data cannot tell apart a lead BKREA never saw, one it pitched and lost to another broker, and one it chose to pass on.

The same check on all 587 eligible sales (in `crm_handoff.csv`) finds 1 publicly credited to BKREA: 500 Columbus Avenue, 2026-07-29, $28,000,000 (https://bkrea.com/press; signal_A did not fire).

## Top 10 live watchlist (December 2026) - Exploratory / Unvalidated

**No primary trigger passed, so this list is not validated.** Per the pre-registered rule it ranks by the best non-failing trigger (Axis A) on filings dated 2025-12-14 to 2026-12-14, among Manhattan C/D/S buildings in the SOLD size band with no arm's-length deed since 2024-07-01. One filter was added after pre-registration: lots that PLUTO lists as government or tax-exempt owned (owner type C, M, O or X) are left out as non-brokerage targets. Expect a flagged building to sell at roughly 1.35-1.58x the base rate (held-out and in-sample lift), about 3.12% a year against the spec's assumed 2%. Full filing lists are in `live_watchlist.csv`; ranks 1-30 are in `crm_handoff.csv`.

| # | BBL | Address | Owner (HPD / PLUTO) | HPD head officer / managing agent | Siblings | Filings in last 12 months | First / last filing | Notes |
|---|---|---|---|---|---|---|---|---|
| 1 | 1016870047 | 306 East 116 Street | JUSTAL REALTY GROUP INC | ALMINDA JUSTINIANO / JUSTAL REALTY GROUP INC | 0 | 156 HPD-C, 0 ECB, 0 hazardous | 2025-12-18 / 2026-09-28 |  |
| 2 | 1004290047 | 110 East 1 Street | 110 E 1 STREET LLC | PETER TRAN / 110 E 1 STREET LLC | 0 (+ mega link) | 121 HPD-C, 16 ECB, 11 hazardous | 2025-12-15 / 2026-10-22 | linked to a quarantined >50-building manager |
| 3 | 1020580029 | 477 West 142 Street | MANHATTAN LENDING PARTNERS LLC | ALAN WAINTRAUB / Minotaur Management LLC | 6 | 137 HPD-C, 3 ECB, 0 hazardous | 2025-12-17 / 2026-12-10 | co-op building class; owner name suggests a lender (possible REO; verify) |
| 4 | 1020820007 | 557 West 150 Street | 557-563 WEST 150 ST. HDFC | CONNIE MCQUEEN / 557-563 WEST 140 STREET HDFC | 0 | 107 HPD-C, 2 ECB, 1 hazardous | 2025-12-30 / 2026-11-27 | HDFC co-op (resale-restricted); co-op building class |
| 5 | 1020010058 | 634 West 135 Street | WEST 135 STREET 634 REALTY LLC | ANGEL FABIAN / US REALTY CORP | 3 (+ mega link) | 104 HPD-C, 3 ECB, 1 hazardous | 2025-12-31 / 2026-12-10 | linked to a quarantined >50-building manager |
| 6 | 1017700040 | 2240 3 Avenue | HASHMAT MGT CORP | NASIR SASOUNESS / HASHMAT MGT CORP | 21 | 97 HPD-C, 0 ECB, 0 hazardous | 2026-02-10 / 2026-10-16 |  |
| 7 | 1020140020 | 133 West 145 Street | 133 W 145 LLC | JEFF MUSTAFAJ / ANDRES ALCUDIA | 9 | 97 HPD-C, 0 ECB, 0 hazardous | 2026-01-13 / 2026-11-20 |  |
| 8 | 1020020091 | 618 West 136 Street | COLUMBIA HEIGHTS 136 LLC | EDWIN SHIRAZ / EDWIN SHIRAZIAN | 3 | 88 HPD-C, 3 ECB, 1 hazardous | 2025-12-17 / 2026-12-08 |  |
| 9 | 1022390009 | 81 Seaman Avenue | 81 SEAMAN REALTY LLC | CHRIS NEILSON / Tri-Hill Management LLC | 12 | 90 HPD-C, 0 ECB, 0 hazardous | 2026-02-05 / 2026-12-02 |  |
| 10 | 1021650063 | 1471 St Nicholas Avenue | 602 West 184th Street, LLC | PATRICK MCDONNELL / TriHill Management LLC | 40 | 89 HPD-C, 0 ECB, 0 hazardous | 2025-12-16 / 2026-11-13 |  |

## Day 1 internal CRM calibration spec

Public data can say whether a flagged building sold. Only a brokerage's own records can say what the brokerage knew. The handoff file `crm_handoff.csv` (dictionary: `CRM_HANDOFF.md`) is built so BKREA can do this with its own CRM and tools, without this repo: all 587 eligible sales (130 flagged by Axis A, 457 not) plus the 30 live-watchlist buildings, public-record columns filled, CRM columns blank. Nothing here is computed from the blank columns.

1. **Join on BBL, not names.** Each row carries the 10-digit BBL; owner names (ACRIS grantor and grantee, HPD owner, head officer and managing agent) are a secondary, confirm-by-hand match.
2. **Split every sale three ways; this is the core.** For each sale BKREA did not handle, record whether it (a) never saw the opportunity, (b) pitched and lost (and to whom), or (c) knew and chose to pass (and why). Public pages cannot separate these; the `outcome`, `lost_to` and `pass_reason` columns can. Fill the unflagged rows too: they are the comparison group.
3. **Measure the head start.** `date_first_aware` minus `signal_date`: negative means BKREA already knew, positive is how far ahead the public filing was.
4. **Re-test the signal on BKREA's own outcome.** Same statistics and thresholds as the kill-test: do flagged sales differ from unflagged ones in whether BKREA knew in time, pitched or won? Decide on the `primary` rows and confirm on the `holdout` rows, as here. Once `outcome` is filled, BKREA's miss rate among flagged sales is a count, not an estimate.
5. **Close the data gaps going forward.** Snapshot HPD registrations monthly so sponsor links can be read as of any past date (the gap that sank Axis B1 here), log contacts and outcomes on the live rows, and keep the verification gate in front of every list. The same file layout works for BKREA in New York and for BR Advisors / NPCG in Boston, though Boston's deed, assessment and violation data were not checked for this build.

## Gaps, methodological caveats and sources

- **Axis B1 is biased against itself.** Sellers that liquidated several buildings have fewer buildings left on file, and sold siblings are now registered to their buyers. Linked SOLD buildings average 5.0 siblings versus 11.3 for UNSOLD; among those with at least one sibling, B1 fired for 8 of 16 SOLD and 81 of 119 UNSOLD. A deed on a still-registered sibling is mostly the current registrant buying, not selling. Read the B1 FAIL as "not testable with current-only HPD data", not as proof that sponsor distress is irrelevant.
- **Some triggers could never pass.** The maximum possible lift is 1 / UNSOLD rate: 2.27x for B1 and 1.18x for B2, both under 2.5x. Long hold fires for most buildings because ACRIS deeds of $1M+ are searched only back to 2009 (a building with none counts as long-held). Definitions came from the spec and were not changed after seeing results.
- **Case-control assumptions.** The 2% annual turnover base rate is the spec's assumption, not measured here. Odds ratios approximate relative risk because sales are rare. Four primary tests: Holm-adjusted p-values are shown; exploratory rows are labeled and were checked on held-out data.
- **Sample notes.** All 150 SOLD T0s use the deed's document date (median 11 days before recording). SOLD includes a few non-brokered transfers that pass the deed filter (a referee's foreclosure deed, a transfer to Fannie Mae and an HDFC recapitalization appear among the top 20). PLUTO 26v3 attributes are current, so a SOLD building's class and owner type reflect the buyer; owner type X (exempt) appears on 4 SOLD and 10 UNSOLD buildings, type C on 1 UNSOLD.
- **Held-out set is not fully independent.** 33 held-out buildings were conveyed on the same multi-lot deed as one of 22 primary-sample buildings (19 deeds), so the two samples share some transactions.
- **Data currency.** ACRIS data are good through 2026-11-30, so deeds recorded after that are not in either cohort. Manhattan legals were mapped by document-ID range (IDs begin with their creation date); 5 of 49,175 Manhattan deeds recorded since July 2023 have pre-2023 IDs and could be missed there, which is why controls were re-checked against each lot's full history.
- **No cushion on broker capture.** A bound on a firm's true miss rate among flagged sales (somewhere between zero and every sale not publicly credited) is only a theoretical idea. It cannot be computed until CRM records define its inputs, so no such number appears here. `CRM_HANDOFF.md` lists the columns that would make it a direct count.
- **Budget.** 186 of the 300 allowed HTTP requests were used (ledger: `logs/http_ledger.tsv`, including 2 manual reachability checks). `python3 run_calibration.py replay` rebuilds everything from the cached responses with zero network calls. The 13 bkrea.com pages are third-party content and are not committed to the repo (their SHA-256 hashes are in `data/raw/index.tsv`); on a fresh clone, `python3 run_calibration.py live` fetches them once.

**Sources** (NYC Open Data, Socrata SODA API; Last-Modified header at pull time):

- ACRIS Real Property Master: `https://data.cityofnewyork.us/resource/bnx9-e6tj.json` (Last-Modified Wed, 09 Dec 2026 14:50:41 GMT)
- ACRIS Real Property Legals: `https://data.cityofnewyork.us/resource/8h5j-fqxa.json` (Last-Modified Wed, 09 Dec 2026 14:37:35 GMT)
- ACRIS Real Property Parties: `https://data.cityofnewyork.us/resource/636b-3b5g.json` (Last-Modified Wed, 09 Dec 2026 14:39:31 GMT)
- Primary Land Use Tax Lot Output (PLUTO): `https://data.cityofnewyork.us/resource/64uk-42ks.json` (Last-Modified Mon, 23 Nov 2026 20:31:37 GMT)
- HPD Multiple Dwelling Registrations: `https://data.cityofnewyork.us/resource/tesw-yqqr.json` (Last-Modified Tue, 01 Dec 2026 20:26:45 GMT)
- HPD Registration Contacts: `https://data.cityofnewyork.us/resource/feu5-w2e2.json` (Last-Modified Tue, 01 Dec 2026 20:27:26 GMT)
- DOB ECB Violations: `https://data.cityofnewyork.us/resource/6bgk-3dad.json` (Last-Modified Sun, 13 Dec 2026 18:43:40 GMT)
- DOB Violations: `https://data.cityofnewyork.us/resource/3h2n-5cm9.json` (Last-Modified Sun, 13 Dec 2026 18:39:05 GMT)
- HPD Housing Maintenance Code Violations: `https://data.cityofnewyork.us/resource/wvxf-dwi5.json` (Last-Modified Mon, 14 Dec 2026 17:22:58 GMT)
- ACRIS Document Control Codes: `https://data.cityofnewyork.us/resource/7isb-wh4c.json` (doc-type classes)
- bkrea.com public pages (fetched 2026-12-14): `https://bkrea.com/`, `https://bkrea.com/the-bkrea-bob-knakal-team-sales`, `https://bkrea.com/walk-up-buildings-sales`, `https://bkrea.com/elevator-buildings-sales`, `https://bkrea.com/portfolio-sales`, `https://bkrea.com/user-building-sales`, `https://bkrea.com/office-building-sales`, `https://bkrea.com/development-site-sales`, `https://bkrea.com/conversion-properties`, `https://bkrea.com/success-stories`, `https://bkrea.com/press`, `https://bkrea.com/listings`, `https://bkrea.com/insights`

## Verification gate output (`python3 verify_calibration.py`)

<!-- VERIFY_OUTPUT_START -->
```
verify_calibration.py - calibration module gate (no timestamps; same database, same output)
[PASS] 1.1 anti-lookahead: feature records dated after T0-180d: 0 of 7,313 feature_events rows (SOLD, UNSOLD, SOLD_HOLDOUT, UNSOLD_HOLDOUT) are dated after T0-180d; 0 rows carry a window other than [T0-545d, T0-180d]
[PASS] 1.2 anti-lookahead: Axis A / B1 records inside the window: 0 of 6,102 Axis A and B1 evidence rows are dated before T0-545d
[PASS] 1.3 anti-lookahead: Axis B2 history ends at T0-180d: 0 buildings with an observation date other than T0-180d or a deed / financing record after it
[PASS] 1.4 anti-lookahead: CRM handoff signal dates: 0 of 587 historical rows have a window other than [sale-545d, sale-180d] or a signal / evidence date outside it
[PASS] 1.5 pre-registered constants: window 545/180 d, base rate 0.02, mega-cluster > 50, refi 4-10 y, long hold 15 y, $1M deed floor (common.py) and kill-test thresholds 2.5 / 1.5 / 0.05 / 10 (stage4_stats.py) match PREREGISTRATION.md
[PASS] 1.6 pre-registration committed before features and statistics: PREREGISTRATION.md first committed in 0655eea; that commit holds no feature or statistics code
[PASS] 2.1 cohort integrity: 150 SOLD / 200 UNSOLD primary, 437 SOLD / 583 UNSOLD held-out: 0 overlapping BBLs (within or across samples), 0 duplicates, 0 R* (condo) classes, 0 over 250,000 sq ft, 0 outside scope C/D/S
[PASS] 2.2 primary + held-out SOLD = the eligible pool: 587 eligible C/D/S sales = 150 primary + 437 held-out
[PASS] 2.3 SOLD deeds meet the cohort definition: 0 of 587 SOLD deeds fail DEED / $3M-$30M / recorded 2025-01-01..2026-10-31 / percent_trans 100
[PASS] 2.4 controls had no arm's-length sale: 0 DEEDs of $1M+ recorded 2024-07-01..2026-12-01 in the full ACRIS history of the 783 controls
[PASS] 3.1 minimum cohort sizes: SOLD 150 (>= 50), UNSOLD 200 (>= 75)
[PASS] 3.2 every stage logged in calibration_runs: 1 run; status ok for acris_sold_cohort, pluto_control_cohort, hpd_entity_resolution, axis_a_distress, axis_b_sponsor_capital, calibration_stats, live_watchlist, holdout_replication, capture_spotcheck, crm_handoff
[PASS] 3.3 HTTP budget: 186 of 300 requests used (logs/http_ledger.tsv)
[PASS] 4.1 signal_A and B2 rebuilt from raw evidence: 0 mismatches when Axis A counts and signal_A are rebuilt from feature_events and B2 from financing age, over 350 primary and 1020 held-out buildings
[PASS] 4.2 kill-test statistics recomputed: 13 triggers: 2x2 counts, lift + Katz CI, odds ratio + Woolf CI, Fisher p, Bayes P(sale), verdicts, Holm p and the Mantel-Haenszel OR all match calibration_stats to 1e-9 relative
[PASS] 4.3 held-out replication recomputed: 9 triggers on 437 held-out SOLD / 583 controls match replication_stats to 1e-9 relative
[PASS] 4.4 every reported statistic matches the brief and the HTML: 13 results rows, 9 replication rows, the verdict table, the Bayes worked example, the MH odds ratio and the 4 HTML scorecard tiles rebuilt from the recomputed values appear verbatim
[PASS] 5.1 CRM handoff rows: crm_handoff.csv = table crm_handoff: 617 rows x 57 columns; 587 historical (every eligible sale, once) + 30 live; BBLs unique and 10-digit
[PASS] 5.2 CRM columns left blank: 11 fill-in columns present, 0 non-blank cells
[PASS] 5.3 CRM signal columns match the features: 0 mismatches with features / holdout_features (signal_A, counts, refi wall, signal date present iff fired); 130 flagged and 457 unflagged sales; all 30 live rows fired
[PASS] 5.4 public-credit column is yes / no only: all 13 bkrea.com pages read (HTTP 200) and the matcher finds the known 500 Columbus Ave deal; historical rows: 1 yes / 586 no (500 Columbus Avenue); agrees with the 20-row spot-check; blank on live rows
[PASS] 5.5 framing: a non-match is never called a missed lead: in the brief, the dictionary and the HTML, the two banned labels for a non-match occur only in negated form
[PASS] 5.6 data dictionary covers the file: all 57 columns are defined in CRM_HANDOFF.md and its row counts match the CSV
[PASS] 6.1 root deliverables byte-identical: 10 root files match the SHA-256 baseline taken before any calibration code ran; git diff against 7979ae4 is empty for them, and no path outside calibration/ changed
RESULT: ALL 24 CHECKS PASSED
```
<!-- VERIFY_OUTPUT_END -->
