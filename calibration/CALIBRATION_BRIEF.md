# Point-in-Time Origination Calibration: Kill-Test Brief

Manhattan multifamily and mixed-use (building classes C, D, S) | sales recorded 2025-01-01 to 2026-10-31 | built 2026-12-14 from NYC Open Data | pre-registered in `PREREGISTRATION.md` before any feature was computed

## Verdict up front

**No axis passes the pre-registered kill-test (lift of at least 2.5x with p < 0.05 and 10 or more triggered buildings).** Building distress is the only primary signal with a positive association, and it is modest: 1.58x in the primary sample (p = 0.0610, WEAK / MIXED) and 1.35x on 437 held-out sales the analysis had never seen (p = 0.0241). Sponsor spillover and capital pressure fail as specified. The one sub-signal worth carrying forward is the 4-10 year financing vintage ("refinancing wall"): 1.84x in-sample and 1.38x held out (p = 0.0002), still well below the 2.5x bar. In plain terms, on sales the analysis had not seen, a flagged building was about 1.35-1.38 times as likely to sell as the average building, not 2.5 times. These signals can help order a call list; they do not by themselves find deals.

| Axis | Verdict | Lift (SOLD rate / UNSOLD rate) | Fisher p | Why |
|---|---|---|---|---|
| Axis A: Building Distress | **WEAK / MIXED** | 1.58x | 0.0610 | Positive but CI touches 1.0 in-sample; 1.35x (p = 0.0241) held out |
| Axis B1: Sponsor Cross-Portfolio Spillover | **FAIL (KILL)** | 0.48x | 0.0104 | Negative; testable on only 38 SOLD buildings, and biased by HPD keeping only current registrations (see caveats) |
| Axis B2: ACRIS Mortgage/Hold Pressure | **FAIL (KILL)** | 0.93x | 0.1664 | Long-hold half fires for 68.6% of buildings and points the wrong way; refinancing-wall half is positive (exploratory) |
| A + B Combined | **FAIL (KILL)** | 1.01x | 1.0000 | Inherits B1's bias and B2's breadth |

**Post-hoc follow-up (does a sponsor's recent sale of another building make this one *less* likely to sell?):** pre-registered before the data that decides it was pulled and run on held-out sales only, it is **NOT SUPPORTED**: 1.29x (p = 0.4865), the opposite direction and not significant, on the 97 of 437 held-out sales that could be linked to a sponsor. It does not change the B1 verdict. Details below the held-out replication.

**Data correction (2026-12-14), made after the first run:** ACRIS files some Manhattan deeds and mortgages under another borough's recording office, and the first run read Manhattan's office only. With every office included, no control turns out to have sold, no sale date moves and no primary verdict changes. One other verdict changes: the held-out row "A AND B2 on all buildings" moves from 1.52x (WEAK / MIXED) to 1.48x (FAIL (KILL)). Every number in this brief includes the correction; before-and-after values are in *Correction: documents filed under other ACRIS recording offices*, below the follow-up.

**Post-hoc sweep of cut points, signs and combining rules:** of 75 rules tried on the primary sample (8 of them the pre-registered ones), the strongest for each axis is one the pre-registration already used: ECB + DOB hazardous + HPD C >= 3 (the sum part of `signal_A`) for Axis A and last any financing 4-10 years before (the refinancing wall) for Axis B2. On the held-out sales they read 1.36x and 1.38x, so both FAIL (KILL) under the kill-test rule, and the Axis A peak at 3 filings does not beat the search (family-wise p 0.2394). No Axis A component points the wrong way; long hold does, by more than the search explains. The refinancing wall without long hold reads 2.67x on the primary sample and is untested; it needs a fresh sample. Details in *Post-hoc sweep*, below the follow-up.

## Calibration results (pre-registered primary tests, then exploratory components)

Primary sample: 150 SOLD vs 200 matched UNSOLD. "linked" = buildings whose HPD registration is valid at T0 (38 SOLD, 184 UNSOLD). Lift = SOLD trigger rate / UNSOLD trigger rate (Katz 95% CI). Odds ratio with Woolf 95% CI. P(sale) = Bayes-adjusted annual sale probability for a triggered building at a 2.0% base rate.

| Trigger | Population (SOLD / UNSOLD) | SOLD rate | UNSOLD rate | Relative lift [95% CI] | Odds ratio [95% CI] | Fisher p | Holm p | P(sale) if triggered | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| Axis A: Building Distress | all 150 / 200 | 21.3% (32/150) | 13.5% (27/200) | 1.58x [0.99, 2.52] | 1.74 [0.99, 3.05] | 0.0610 | 0.1830 | 3.12% | **WEAK / MIXED** |
| Axis B1: Sponsor Cross-Portfolio Spillover | linked 38 / 184 | 21.1% (8/38) | 44.0% (81/184) | 0.48x [0.25, 0.90] | 0.34 [0.15, 0.78] | 0.0104 | 0.0415 | 0.97% | **FAIL (KILL)** |
| Axis B2: ACRIS Mortgage/Hold Pressure | all 150 / 200 | 78.0% (117/150) | 84.0% (168/200) | 0.93x [0.84, 1.03] | 0.68 [0.39, 1.16] | 0.1664 | 0.3329 | 1.86% | **FAIL (KILL)** |
| A + B Combined (B = B1 OR B2) | linked 38 / 184 | 13.2% (5/38) | 13.0% (24/184) | 1.01x [0.41, 2.48] | 1.01 [0.36, 2.84] | 1.0000 | 1.0000 | 2.02% | **FAIL (KILL)** |
| A component: ECB Class-1 / Stop Work >= 1 | all 150 / 200 | 4.0% (6/150) | 4.0% (8/200) | 1.00x [0.35, 2.82] | 1.00 [0.34, 2.95] | 1.0000 | n/a | 2.00% | **exploratory (no verdict)** |
| A component: ECB + DOB-hazard + HPD-C >= 3 | all 150 / 200 | 19.3% (29/150) | 11.5% (23/200) | 1.68x [1.01, 2.78] | 1.84 [1.02, 3.34] | 0.0485 | n/a | 3.32% | **exploratory (no verdict)** |
| A component: HPD Class C >= 1 | all 150 / 200 | 24.0% (36/150) | 18.5% (37/200) | 1.30x [0.86, 1.95] | 1.39 [0.83, 2.33] | 0.2325 | n/a | 2.58% | **exploratory (no verdict)** |
| B1 component: sibling distress | linked 38 / 184 | 21.1% (8/38) | 42.9% (79/184) | 0.49x [0.26, 0.93] | 0.35 [0.15, 0.82] | 0.0168 | n/a | 0.99% | **exploratory (no verdict)** |
| B1 component: sibling deed >= $1M | linked 38 / 184 | 7.9% (3/38) | 6.5% (12/184) | 1.21x [0.36, 4.08] | 1.23 [0.33, 4.58] | 0.7258 | n/a | 2.41% | **exploratory (no verdict)** |
| B2 component: refinancing wall (4-10 yr financing vintage) | all 150 / 200 | 38.7% (58/150) | 21.0% (42/200) | 1.84x [1.32, 2.58] | 2.37 [1.48, 3.81] | 0.0003 | n/a | 3.62% | **exploratory (no verdict)** |
| B2 variant: refinancing wall, MTGE-only (spec wording) | all 150 / 200 | 31.3% (47/150) | 18.0% (36/200) | 1.74x [1.19, 2.54] | 2.08 [1.26, 3.42] | 0.0050 | n/a | 3.43% | **exploratory (no verdict)** |
| B2 component: long hold (no deed >= $1M in 15 yrs) | all 150 / 200 | 58.0% (87/150) | 76.5% (153/200) | 0.76x [0.65, 0.89] | 0.42 [0.27, 0.67] | 0.0003 | n/a | 1.52% | **exploratory (no verdict)** |
| A AND B2 on all buildings | all 150 / 200 | 16.0% (24/150) | 8.0% (16/200) | 2.00x [1.10, 3.63] | 2.19 [1.12, 4.29] | 0.0266 | n/a | 3.92% | **exploratory (no verdict)** |

Bayes adjustment for case-control sampling (base rate pi = 0.02 per year): `P(sale | trigger) = r1*pi / (r1*pi + r0*(1 - pi))`, with r1 = SOLD trigger rate and r0 = UNSOLD trigger rate. Example, Axis A: 0.2133 x 0.02 / (0.2133 x 0.02 + 0.1350 x 0.98) = 3.12%, versus 1.82% for an untriggered building.

Rows below the four primary tests are exploratory: they carry no verdict and were not used to choose anything. Size-adjusted (Mantel-Haenszel, building-size terciles) odds ratio for Axis A: 2.14.

### Held-out replication (added after the primary verdicts; definitions unchanged)

The primary sample used 150 of the 587 eligible SOLD buildings. The other 437 were never examined; they were matched to 583 fresh controls with the same procedure and seed, and every trigger that does not need HPD links was re-run with the pre-registered definitions. This cannot change a verdict above. It shows which in-sample results hold up.

| Trigger | SOLD rate | UNSOLD rate | Lift [95% CI] | Fisher p | Same rule applied | In-sample lift | Same direction |
|---|---|---|---|---|---|---|---|
| Axis A: Building Distress | 22.4% (98/437) | 16.6% (97/583) | 1.35x [1.05, 1.73] | 0.0241 | FAIL (KILL) | 1.58x | yes |
| Axis B2: ACRIS Mortgage/Hold Pressure | 79.9% (349/437) | 81.5% (475/583) | 0.98x [0.92, 1.04] | 0.5217 | FAIL (KILL) | 0.93x | yes |
| A component: ECB Class-1 / Stop Work >= 1 | 7.8% (34/437) | 3.3% (19/583) | 2.39x [1.38, 4.13] | 0.0016 | WEAK / MIXED | 1.00x | no |
| A component: ECB + DOB-hazard + HPD-C >= 3 | 20.8% (91/437) | 15.3% (89/583) | 1.36x [1.05, 1.78] | 0.0249 | FAIL (KILL) | 1.68x | yes |
| A component: HPD Class C >= 1 | 27.7% (121/437) | 23.2% (135/583) | 1.20x [0.97, 1.48] | 0.1084 | FAIL (KILL) | 1.30x | yes |
| B2 component: refinancing wall (4-10 yr financing vintage) | 40.3% (176/437) | 29.2% (170/583) | 1.38x [1.16, 1.64] | 0.0002 | FAIL (KILL) | 1.84x | yes |
| B2 variant: refinancing wall, MTGE-only (spec wording) | 32.7% (143/437) | 25.6% (149/583) | 1.28x [1.06, 1.55] | 0.0142 | FAIL (KILL) | 1.74x | yes |
| B2 component: long hold (no deed >= $1M in 15 yrs) | 60.9% (266/437) | 69.5% (405/583) | 0.88x [0.80, 0.96] | 0.0051 | FAIL (KILL) | 0.76x | yes |
| A AND B2 on all buildings | 18.8% (82/437) | 12.7% (74/583) | 1.48x [1.11, 1.97] | 0.0084 | FAIL (KILL) | 2.00x | yes |

Effects shrink out of sample (the usual winner's-curse pattern): refinancing wall 1.84x -> 1.38x, Axis A 1.58x -> 1.35x. Long hold is negative in both samples: long-held buildings sell less, not more. ECB Class-1 / stop-work alone was flat in-sample (14 triggered) but 2.39x held out; treat that as a lead to test, not a finding.

**Coverage correction (2026-12-14).** 27 of the 1,020 held-out windows (11 sales, 16 controls) began up to 35 days before the Manhattan violation pulls, which started at the primary sample's earliest window (2023-07-05). The missing days, 2023-05-31 to 2023-07-04, were pulled for the same three datasets (1,001 ECB, 22 DOB hazardous-type and 4,010 HPD Class C filings). None of them falls inside any held-out building's window, so this correction changed no replicated number and nothing in the CRM file.

### Post-hoc follow-up: does a sibling sale predict *fewer* sales? (held-out only; pre-registered in Addendum A)

**Labeled post-hoc; the Axis B1 verdict above (FAIL (KILL)) is unchanged.** B1 came out at 0.48x, below 1, which raised the reverse reading: a sponsor that recently sold another building has cash from that sale, so it may be *less* likely to sell this one. Because the idea came after the in-sample result, it was written into `PREREGISTRATION.md` (Addendum A, commit 7e99860) with a fixed decision rule before the data that decides it was pulled, and tested only on the 437 held-out sales and their 583 controls. In-sample, the sibling-deed part of B1 had already pointed the other way (1.21x, p = 0.7258); the 0.48x came from sibling violations, which this test leaves out.

Trigger `sibling_sale_win`: a linked, non-quarantined sibling (same HPD head officer or managing agent at the same business address, any borough) had an ACRIS deed of $1M+ recorded inside the subject's window [T0-545d, T0-180d]. Decision rule, fixed in advance: SUPPORTED needs lift <= 0.40 and Fisher p < 0.05; lift < 1 with p < 0.05 but above 0.40 is DIRECTION CONFIRMED, WEAK; fewer than 10 linked held-out sales or fewer than 10 triggered buildings is NOT TESTABLE; anything else is NOT SUPPORTED. The sponsor-side version is tested the same way only if 10 or more buildings trigger; otherwise only its counts are reported.

| Test (held-out, linked buildings) | SOLD rate | UNSOLD rate | Lift [95% CI] | Odds ratio [95% CI] | Fisher p | Pre-registered decision |
|---|---|---|---|---|---|---|
| Sibling sale in window (any linked sibling, deed >= $1M) | 7.2% (7/97) | 5.6% (30/535) | 1.29x [0.58, 2.85] | 1.31 [0.56, 3.07] | 0.4865 | **NOT SUPPORTED** |
| Sibling sale in window, sponsor on the selling side | 1.0% (1/97) | 1.1% (6/535) | n/a | n/a | n/a | **COUNTS ONLY (fewer than 10 triggered)** |

**Result: NOT SUPPORTED.** Buildings whose sponsor had a sibling sale in the window sold *more* often, not less (7.2% vs 5.6%), but the interval runs from 0.58 to 2.85 and p = 0.4865, so the data neither support the hypothesis nor establish the opposite. Being post-hoc and not significant, the 1.29x is not a signal to use either. Before the recording-office correction below, the same test gave 1.95x (p = 0.1453, NOT SUPPORTED); the correction found 18 more in-window sibling deeds (14 of them sponsor purchases), and the decision is the same.

- **How many buildings could be linked:** 97 of the 437 held-out sales (22.2%). 396 are HPD-registered, but for most of them the registration already reflects the buyer. 535 of the 583 controls are registered and usable. 50 of the 97 linked sales and 334 of the 535 linked controls have at least one sibling (1,012 distinct sponsor keys, 97 of them quarantined for covering more than 50 buildings; 3,916 sibling lots, 907 outside Manhattan).
- **What the sibling sales were:** 52 distinct deeds fell inside a window (70 subject-sibling-deed rows; 15 on a sibling outside Manhattan). Matching the ACRIS grantor and grantee names against the owner on the sibling's current HPD registration, the sponsor was the **buyer** on 38, the **seller** on 6, and 8 are unclear. Only 7 buildings (1 sale and 6 controls) had a sponsor-side sale in the window, below the 10 the rule needs, so that version is counts only.
- **The HPD caveat, restated:** HPD keeps only each building's current registration. A sale can be linked only while the seller's registration is still on file, which left 340 of the 437 held-out sales out and makes the 97 that remain a non-random group. And a sibling the sponsor sold is usually re-registered by its buyer and drops out of the sponsor's cluster, so the sibling sales this test can see are mostly purchases (38 of 52 deeds) and the sponsor-side sales the idea is about are nearly invisible. Answering it properly needs dated registration snapshots or an owner map (Day 1 spec, item 5).
- **Other limits:** 41 of the 69 subject-sibling pairs with an in-window deed are linked only through a shared managing agent, so a "sibling" is often another client of the same manager rather than the same owner (the same key rule as B1). Timing: the held-out sales' own HPD contacts and deed parties had been pulled for the CRM file before Addendum A was written, so the number of linkable sales was already visible; nothing that links a held-out building to its siblings (the controls' contacts, the citywide name search, sibling registrations, other-borough sibling legals, deed parties) had been pulled. The deed records come from the Stage 1 ACRIS table (office 1, pulled for the cohort build) and the other-office table added by the correction; neither says which buildings are siblings (see the note at the end of `PREREGISTRATION.md`).

### Post-hoc sweep of cut points, signs and combining rules (Addendum B)

None of the cut points came from data or from a primary source: the Axis A rule, the 4-10 year refinancing wall, the $1M floor and the window come from the spec (the Axis A rule was its example), and the 15-year long hold was chosen at pre-registration. Addendum B was committed in aceb09a before the grid was run on the real sold / unsold labels (one table of the Axis A sum by cohort had been looked at while answering the question; the addendum lists it). It tried 75 rules on the primary sample, 8 of them the pre-registered ones. Axis A, 36 rules: each component alone at 1, 2, 3, 5 and 10 filings; the sum ECB (any class) + DOB hazardous + HPD Class C; the same sum with ECB Class 1 only; filings from at least 2 or all 3 sources (the multiplicative form); and the current composite at other cut points. Axis B2, 39 rules: refinancing bands from 2-7 to 5-12 years, for any financing and for MTGE only; no $1M+ deed in 3, 5, 10 or 15 years; and three ways of combining the refinancing wall with long hold. Each rule carries a family-wise p from 10,000 shuffles of the sold / unsold labels: the share of shuffles in which some rule of the same axis looks at least as strong. Below 0.05 a rule beats the search; above it, luck alone could produce a rule this strong. The strongest positive rule per axis was then tested once on the 437 held-out sales. Axis B1 was not swept (38 linked sales). The pre-registered verdicts above are unchanged; everything here is post-hoc.

**Result: the strongest rule for each axis is one the pre-registration already used, and on the held-out sales neither passes the kill-test.**

| Axis | Strongest rule (picked on the primary sample) | Primary: SOLD vs UNSOLD triggered, lift [95% CI] | Held-out: SOLD vs UNSOLD triggered, lift [95% CI], p and Holm p over the two tests | Kill-test on held-out |
|---|---|---|---|---|
| Axis A | ECB + DOB hazardous + HPD C >= 3 | 29/150 vs 23/200, 1.68x [1.01, 2.78], p 0.0485, family-wise p 0.2394 | 91/437 vs 89/583, 1.36x [1.05, 1.78], p 0.0249, Holm p 0.0249 | **FAIL (KILL)** |
| Axis B2 | last any financing 4-10 years before | 58/150 vs 42/200, 1.84x [1.32, 2.58], p 0.0003, family-wise p 0.0049 | 176/437 vs 170/583, 1.38x [1.16, 1.64], p 0.0002, Holm p 0.0005 | **FAIL (KILL)** |

- **Why 3 for Axis A:** the sum ECB + DOB hazardous + HPD Class C reads 1.19x at 1 filing, 1.42x at 2, 1.68x at 3, 1.58x at 5 and 1.50x at 10. Three is the peak, but the peak does not beat the search: family-wise p 0.2394, so about 1 in 4 label shuffles produce an Axis A rule at least this strong. On the held-out sales it reads 1.36x (p 0.0249), below the 1.5x floor. It is the existing `A_sev3` row, so this held-out number was in the brief before the sweep.
- **Axis A signs:** no Axis A rule points the wrong way; the lowest is ECB Class 1 / stop work >= 1 at 1.00x (6/150 vs 8/200). What association there is sits in HPD Class C (1.30x at 1 filing, 1.85x at 5); ECB filings of any class read 1.04x at 1. The Class 1 / stop-work prong of `signal_A` adds 7 buildings (3 sales, 4 controls) to the sum, which is why `signal_A` (1.58x) reads below the sum alone (1.68x). On the held-out sales ECB Class 1 / stop work >= 1 read 2.39x (replication above), so it stays a lead to test.
- **Sum vs. product:** a product of counts fires only when every source in it has a filing. ECB x DOB x HPD never fires in the primary sample: DOB hazardous-type violations are rare (1,066 in Manhattan from 2023-05-31 to 2026-12-07) and none of the 350 primary buildings had one in its window. ECB x HPD Class C, i.e. filings from both, reads 1.33x on 16 buildings (with DOB absent, the buildings of the "at least 2 sources" rule), below the sum's 1.68x. The sum is the stronger form here, though neither passes.
- **Axis B2 cut points:** the strongest rule is the current refinancing wall (last financing of any type 4-10 years before), and it beats the search (family-wise p 0.0049). 12 of the 32 refinancing bands do; each of them reaches back 10 or 12 years, and no band ending at 7 or 8 years does. On the held-out sales the wall reads 1.38x (p 0.0002): a real but modest association, below the 1.5x floor. It is the existing `B2_refi` row, so this held-out number was in the brief before the sweep.
- **Axis B2 signs:** long hold points the wrong way, by more than the search explains: no $1M+ deed in the 15 years before reads 0.76x (87/150 vs 153/200, family-wise p 0.0038), and 0.88x on the held-out sales (replication above). Its mirror image, a $1M+ deed within the 15 years before, reads 1.79x (63/150 vs 47/200), as strong as the refinancing wall on the primary sample (z 3.65 against 3.58). The mirror was not a rule of its own in the grid, so it was not tested; from the held-out counts already above (266/437 vs 405/583 for long hold) it reads 1.28x there, below the 1.5x floor.
- **Combining rules:** B2 as registered (refinancing OR long hold) reads 0.93x because it joins a positive and a negative piece. The refinancing wall without long hold (refinancing 4-10 years ago AND a $1M+ deed within 15 years) reads 2.67x (30/150 vs 15/200, family-wise p 0.0109), the highest lift of any eligible rule. It ranks below the wall on z (3.34 against 3.58), so it was not the pick and was not tested. Both of its parts have already been read on the held-out sales (1.38x and 0.88x), so a clean test needs a fresh sample of sales outside this frame.

The five strongest positive rules per axis, then the two strongest negative ones where any exist (eligible rules only: at least 10 buildings triggered and 10 not; family-wise p over the axis's grid). No eligible Axis A rule has a negative z. "All filings" in a rule's name means ECB + DOB hazardous + HPD C. Every rule is in `sweep_grid.csv`; for the 9 rules that no primary building triggers, their lift, odds ratio and z are left blank there.

| Axis | Rule | SOLD vs UNSOLD triggered | Lift [95% CI] | Fisher p | Family-wise p |
|---|---|---|---|---|---|
| Axis A | ECB + DOB hazardous + HPD C >= 3 (current: `severe_total_win >= 3`) | 29/150 vs 23/200 | 1.68x [1.01, 2.78] | 0.0485 | 0.2394 |
| Axis A | ECB Class 1 + DOB hazardous >= 1, or all filings >= 3 (current: `signal_A`) | 32/150 vs 27/200 | 1.58x [0.99, 2.52] | 0.0610 | 0.2958 |
| Axis A | HPD Class C >= 3 | 26/150 vs 21/200 | 1.65x [0.97, 2.82] | 0.0809 | 0.3437 |
| Axis A | ECB Class 1 + DOB hazardous + HPD C >= 3 | 26/150 vs 21/200 | 1.65x [0.97, 2.82] | 0.0809 | 0.3437 |
| Axis A | HPD Class C >= 5 | 18/150 vs 13/200 | 1.85x [0.93, 3.65] | 0.0875 | 0.4012 |
| Axis B2 | last any financing 4-10 years before (current: `refi_wall`) | 58/150 vs 42/200 | 1.84x [1.32, 2.58] | 0.0003 | 0.0049 |
| Axis B2 | last any financing 3-10 years before | 75/150 vs 63/200 | 1.59x [1.22, 2.06] | 0.0006 | 0.0070 |
| Axis B2 | last any financing 2-10 years before | 81/150 vs 71/200 | 1.52x [1.20, 1.93] | 0.0007 | 0.0080 |
| Axis B2 | last MTGE only 3-10 years before | 59/150 vs 45/200 | 1.75x [1.26, 2.42] | 0.0009 | 0.0091 |
| Axis B2 | last any financing 5-10 years before | 50/150 vs 35/200 | 1.90x [1.31, 2.78] | 0.0010 | 0.0096 |
| Axis B2 | no deed of $1M+ in the 15 years before (current: `long_hold`) | 87/150 vs 153/200 | 0.76x [0.65, 0.89] | 0.0003 | 0.0038 |
| Axis B2 | no deed of $1M+ in the 10 years before | 113/150 vs 168/200 | 0.90x [0.80, 1.00] | 0.0569 | 0.4436 |

### Correction: documents filed under other ACRIS recording offices (2026-12-14)

ACRIS's `recorded_borough` is the recording office a document was filed under, not the borough of the property. The first run read every Manhattan building's deeds and mortgages from office 1 only. Most documents citywide carry office 1, but some Manhattan ones carry office 2, 3 or 4: 86 of the 3,034 Manhattan deeds of $1M+ with 2023-2026 document IDs (2.8%). Going the other way, most deeds on sibling buildings outside Manhattan carry office 1, and the first run had looked those up under offices 2-5 only. One request pulled every deed and mortgage of $1M+ filed under another office, with the same filters as the Stage 1 pull (42,651 documents), and every step that reads ACRIS history now uses all offices. No sample was redrawn, and no definition, window or threshold changed.

- **The samples hold.** Checked against every office, none of the 783 controls (primary and held-out) had an arm's-length sale between 2024-07-01 and 2026-12-01, and no eligible sale moves to an earlier sale date. 143 of the 1,370 sampled buildings have at least one deed or mortgage filed under another office; those records are what moved the numbers below.
- **The sale frame missed 8 sales:** scope-eligible sales (C/D/S, $3M-$30M, recorded 2025-01-01 to 2026-10-31) filed under another office, against 587 in the frame (1.3% of the total). They are in neither sample nor in `crm_handoff.csv`; `CRM_HANDOFF.md` lists them so they can be added by hand.
- **What changed underneath:** long hold switched off where an earlier deed turned up (primary: 8 sales, 2 controls; held-out: 18 sales, 23 controls), and the refinancing wall changed where a mortgage turned up (primary: on for 5 buildings; held-out: on for 24 buildings, off for 2). In the follow-up, 18 more in-window sibling deeds were found (15 on siblings outside Manhattan filed under office 1, 3 on Manhattan siblings filed under offices 3-4); the trigger switched on for 1 sale and 13 controls.
- **Live list and CRM file:** 9 lots that fired on the live scan had in fact sold since 2024-07-01 under another office and are dropped (2,819 triggered lots remain; none scored high enough for the top 30, which is unchanged). In `crm_handoff.csv`, `refi_wall_4_10y` changed on 15 historical sales and 1 live row; `signal_A_fired` and every other signal column are unchanged.

| Sample | Trigger | As first reported (SOLD vs UNSOLD triggered, lift [95% CI], p) | Corrected | Verdict |
|---|---|---|---|---|
| Primary | Axis B1: Sponsor Cross-Portfolio Spillover | 8/38 vs 81/184, 0.48x [0.25, 0.90], p 0.0104 | unchanged | FAIL (KILL) (unchanged) |
| Primary | Axis B2: ACRIS Mortgage/Hold Pressure | 121/150 vs 170/200, 0.95x [0.86, 1.05], p 0.3139 | 117/150 vs 168/200, 0.93x [0.84, 1.03], p 0.1664 | FAIL (KILL) (unchanged) |
| Primary | A + B Combined (B = B1 OR B2) | 5/38 vs 24/184, 1.01x [0.41, 2.48], p 1.0000 | unchanged | FAIL (KILL) (unchanged) |
| Primary | B1 component: sibling deed >= $1M | 3/38 vs 10/184, 1.45x [0.42, 5.03], p 0.4704 | 3/38 vs 12/184, 1.21x [0.36, 4.08], p 0.7258 | exploratory (unchanged) |
| Primary | B2 component: refinancing wall (4-10 yr financing vintage) | 55/150 vs 40/200, 1.83x [1.29, 2.60], p 0.0007 | 58/150 vs 42/200, 1.84x [1.32, 2.58], p 0.0003 | exploratory (unchanged) |
| Primary | B2 variant: refinancing wall, MTGE-only (spec wording) | 42/150 vs 31/200, 1.81x [1.20, 2.73], p 0.0052 | 47/150 vs 36/200, 1.74x [1.19, 2.54], p 0.0050 | exploratory (unchanged) |
| Primary | B2 component: long hold (no deed >= $1M in 15 yrs) | 95/150 vs 155/200, 0.82x [0.71, 0.94], p 0.0042 | 87/150 vs 153/200, 0.76x [0.65, 0.89], p 0.0003 | exploratory (unchanged) |
| Primary | A AND B2 on all buildings | 25/150 vs 16/200, 2.08x [1.15, 3.76], p 0.0179 | 24/150 vs 16/200, 2.00x [1.10, 3.63], p 0.0266 | exploratory (unchanged) |
| Held-out | Axis B2: ACRIS Mortgage/Hold Pressure | 356/437 vs 488/583, 0.97x [0.92, 1.03], p 0.3580 | 349/437 vs 475/583, 0.98x [0.92, 1.04], p 0.5217 | FAIL (KILL) (unchanged) |
| Held-out | B2 component: refinancing wall (4-10 yr financing vintage) | 166/437 vs 158/583, 1.40x [1.17, 1.68], p 0.0002 | 176/437 vs 170/583, 1.38x [1.16, 1.64], p 0.0002 | FAIL (KILL) (unchanged) |
| Held-out | B2 variant: refinancing wall, MTGE-only (spec wording) | 133/437 vs 135/583, 1.31x [1.07, 1.61], p 0.0097 | 143/437 vs 149/583, 1.28x [1.06, 1.55], p 0.0142 | FAIL (KILL) (unchanged) |
| Held-out | B2 component: long hold (no deed >= $1M in 15 yrs) | 284/437 vs 428/583, 0.89x [0.81, 0.96], p 0.0047 | 266/437 vs 405/583, 0.88x [0.80, 0.96], p 0.0051 | FAIL (KILL) (unchanged) |
| Held-out | A AND B2 on all buildings | 83/437 vs 73/583, 1.52x [1.14, 2.03], p 0.0049 | 82/437 vs 74/583, 1.48x [1.11, 1.97], p 0.0084 | **WEAK / MIXED -> FAIL (KILL)** |
| Follow-up (held-out, linked) | Sibling sale in window (any linked sibling, deed >= $1M) | 6/97 vs 17/535, 1.95x [0.79, 4.81], p 0.1453 | 7/97 vs 30/535, 1.29x [0.58, 2.85], p 0.4865 | NOT SUPPORTED (unchanged) |
| Follow-up (held-out, linked) | Sibling sale in window, sponsor on the selling side | 1/97 vs 4/535 | 1/97 vs 6/535 | counts only (unchanged) |

## Entity resolution and fee-manager audit

- **Cohort build:** 6,798 Manhattan `DEED` documents of $3M-$30M -> 764 eligible C/D/K/O/S buildings after hygiene filters (funnel in `calibration.duckdb`, table `sold_hygiene_funnel`) -> 587 C/D/S -> 150 sampled with seed 42. Controls: 200 buildings matched on building class and ZIP (195 at that level), inside the SOLD size band (3,482-44,551 sq ft), with no arm's-length deed of $1M+ from 2024-07-01 to 2026-12-01, re-checked against each lot's full ACRIS history under every recording office (0 failures).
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

**No primary trigger passed, so this list is not validated.** Per the pre-registered rule it ranks by the best non-failing trigger (Axis A) on filings dated 2025-12-14 to 2026-12-14, among Manhattan C/D/S buildings in the SOLD size band with no arm's-length deed since 2024-07-01 under any ACRIS recording office. One filter was added after pre-registration: lots that PLUTO lists as government or tax-exempt owned (owner type C, M, O or X) are left out as non-brokerage targets. Expect a flagged building to sell at roughly 1.35-1.58x the base rate (held-out and in-sample lift), about 3.12% a year against the spec's assumed 2%. Full filing lists are in `live_watchlist.csv`; ranks 1-30 are in `crm_handoff.csv`.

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

Public data can say whether a flagged building sold. Only a brokerage's own records can say what the brokerage knew. The handoff file `crm_handoff.csv` (dictionary: `CRM_HANDOFF.md`) is built so BKREA can do this with its own CRM and tools, without this repo: all 587 eligible sales in the frame (130 flagged by Axis A, 457 not) plus the 30 live-watchlist buildings, public-record columns filled, CRM columns blank; `CRM_HANDOFF.md` lists 8 more sales filed under another ACRIS recording office that the frame missed. Nothing here is computed from the blank columns.

1. **Join on BBL, not names.** Each row carries the 10-digit BBL; owner names (ACRIS grantor and grantee, HPD owner, head officer and managing agent) are a secondary, confirm-by-hand match.
2. **Split every sale three ways; this is the core.** For each sale BKREA did not handle, record whether it (a) never saw the opportunity, (b) pitched and lost (and to whom), or (c) knew and chose to pass (and why). Public pages cannot separate these; the `outcome`, `lost_to` and `pass_reason` columns can. Fill the unflagged rows too: they are the comparison group.
3. **Measure the head start.** `date_first_aware` minus `signal_date`: negative means BKREA already knew, positive is how far ahead the public filing was.
4. **Re-test the signal on BKREA's own outcome.** Same statistics and thresholds as the kill-test: do flagged sales differ from unflagged ones in whether BKREA knew in time, pitched or won? Decide on the `primary` rows and confirm on the `holdout` rows, as here. Once `outcome` is filled, BKREA's miss rate among flagged sales is a count, not an estimate.
5. **Close the data gaps going forward.** Snapshot HPD registrations monthly so sponsor links can be read as of any past date (the gap that sank Axis B1 here), log contacts and outcomes on the live rows, and keep the verification gate in front of every list. The same file layout works for BKREA in New York and for BR Advisors / NPCG in Boston, though Boston's deed, assessment and violation data were not checked for this build.

## Gaps, methodological caveats and sources

- **Axis B1 is biased against itself.** Sellers that liquidated several buildings have fewer buildings left on file, and sold siblings are now registered to their buyers. Linked SOLD buildings average 5.0 siblings versus 11.3 for UNSOLD; among those with at least one sibling, B1 fired for 8 of 16 SOLD and 81 of 119 UNSOLD. A deed on a still-registered sibling is mostly the current registrant buying, not selling (on held-out data, 38 of 52 in-window sibling deeds). Read the B1 FAIL as "not testable with current-only HPD data", not as proof that sponsor distress is irrelevant.
- **Some triggers could never pass.** The maximum possible lift is 1 / UNSOLD rate: 2.27x for B1 and 1.19x for B2, both under 2.5x. Long hold fires for most buildings because ACRIS deeds of $1M+ are searched only back to 2009 (a building with none counts as long-held). Definitions came from the spec, except the 15-year long-hold cut-off, which was set at pre-registration; none was changed after seeing results. The post-hoc sweep (Addendum B) tries other cut points and changes no verdict.
- **Case-control assumptions.** The 2% annual turnover base rate is the spec's assumption, not measured here. Odds ratios approximate relative risk because sales are rare. Four primary tests: Holm-adjusted p-values are shown; exploratory rows are labeled and were checked on held-out data.
- **Sample notes.** All 150 SOLD T0s use the deed's document date (median 11 days before recording). SOLD includes a few non-brokered transfers that pass the deed filter (a referee's foreclosure deed, a transfer to Fannie Mae and an HDFC recapitalization appear among the top 20). PLUTO 26v3 attributes are current, so a SOLD building's class and owner type reflect the buyer; owner type X (exempt) appears on 4 SOLD and 10 UNSOLD buildings, type C on 1 UNSOLD.
- **Held-out set is not fully independent.** 33 held-out buildings were conveyed on the same multi-lot deed as one of 22 primary-sample buildings (19 deeds), so the two samples share some transactions.
- **Data currency.** ACRIS data are good through 2026-11-30, so deeds recorded after that are not in either cohort. Manhattan legals were mapped by document-ID range (IDs begin with their creation date); 5 of 49,175 Manhattan deeds recorded since July 2023 have pre-2023 IDs and could be missed there, which is why controls were re-checked against each lot's full history.
- **No cushion on broker capture.** A bound on a firm's true miss rate among flagged sales (somewhere between zero and every sale not publicly credited) is only a theoretical idea. It cannot be computed until CRM records define its inputs, so no such number appears here. `CRM_HANDOFF.md` lists the columns that would make it a direct count.
- **Budget.** 224 of the 300 allowed HTTP requests were used (ledger: `logs/http_ledger.tsv`, including 2 manual reachability checks and 2 diagnostic counts of ACRIS documents by recording office; a few early responses that the corrected pipeline no longer reads stay cached as an audit trail, see `README.md`). `python3 run_calibration.py replay` rebuilds everything from the cached responses with zero network calls. The 13 bkrea.com pages are third-party content and are not committed to the repo (their SHA-256 hashes are in `data/raw/index.tsv`); on a fresh clone, `python3 run_calibration.py live` fetches them once.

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
[PASS] 1.1 anti-lookahead: feature records dated after T0-180d: 0 of 7,469 feature_events rows (SOLD, UNSOLD, SOLD_HOLDOUT, UNSOLD_HOLDOUT) are dated after T0-180d; 0 rows carry a window other than [T0-545d, T0-180d]
[PASS] 1.2 anti-lookahead: Axis A / B1 / follow-up records inside the window: 0 of 6,175 Axis A, B1 and follow-up (B1F) evidence rows are dated before T0-545d
[PASS] 1.3 anti-lookahead: Axis B2 history ends at T0-180d: 0 buildings with an observation date other than T0-180d or a deed / financing record after it
[PASS] 1.4 anti-lookahead: CRM handoff signal dates: 0 of 587 historical rows have a window other than [sale-545d, sale-180d] or a signal / evidence date outside it
[PASS] 1.5 pre-registered constants: window 545/180 d, base rate 0.02, mega-cluster > 50, refi 4-10 y, long hold 15 y, $1M deed floor (common.py) and kill-test thresholds 2.5 / 1.5 / 0.05 / 10 (stage4_stats.py) match PREREGISTRATION.md
[PASS] 1.6 pre-registration committed before features and statistics: PREREGISTRATION.md first committed in 0655eea; that commit holds no feature or statistics code
[PASS] 1.7 post-hoc follow-up registered before its code and its data: Addendum A first committed in 7e99860; that commit holds no follow-up code, the file has only been appended to since, all 33 follow-up requests in the ledger are timestamped after it, and the decision rule in stage7_followup.py (0.40 / 0.05 / 10) matches the addendum
[PASS] 1.8 post-hoc sweep registered before its results: Addendum B first committed in aceb09a together with stage9_sweep.py, which is byte-identical today; that commit holds no sweep result (no sweep_grid.csv, no sweep tables in its database, no sweep in its brief); the file has only been appended to since; the grid, the 10,000-shuffle correction and the winner rule in stage9_sweep.py match the addendum, and the brief and the HTML name the commit. The repository cannot show when the grid was first run on the real labels
[PASS] 2.1 cohort integrity: 150 SOLD / 200 UNSOLD primary, 437 SOLD / 583 UNSOLD held-out: 0 overlapping BBLs (within or across samples), 0 duplicates, 0 R* (condo) classes, 0 over 250,000 sq ft, 0 outside scope C/D/S
[PASS] 2.2 primary + held-out SOLD = the eligible pool: 587 eligible C/D/S sales = 150 primary + 437 held-out
[PASS] 2.3 SOLD deeds meet the cohort definition: 0 of 587 SOLD deeds fail DEED / $3M-$30M / recorded 2025-01-01..2026-10-31 / percent_trans 100
[PASS] 2.4 controls had no arm's-length sale: 0 DEEDs of $1M+ recorded 2024-07-01..2026-12-01 in the full ACRIS history (every recording office) of the 783 controls
[PASS] 2.5 violation pulls cover every window: every primary and held-out window lies inside 2023-05-31..2026-04-25, the span of the Manhattan ECB / DOB / HPD-C pulls (main pull from 2023-07-05, plus the slice 2023-05-31..2023-07-04 for held-out windows that start earlier)
[PASS] 2.6 every ACRIS recording office is read: acris_master_all = 401,849 office-1 + 42,651 other-office documents (offices 2/3/4), each once; the other-office pull repeats the office-1 filters and matches its cached response (42,756 rows); Axis B2 rebuilt from the full ACRIS history of all 1,370 primary and held-out buildings matches; no eligible sale's T0 moves; the 8 sales the frame missed (86 of 3,034 Manhattan deeds of $1M+ carry another office) rebuild exactly and are listed in CRM_HANDOFF.md
[PASS] 3.1 minimum cohort sizes: SOLD 150 (>= 50), UNSOLD 200 (>= 75)
[PASS] 3.2 every stage logged in calibration_runs: 1 run; status ok for acris_sold_cohort, pluto_control_cohort, hpd_entity_resolution, axis_a_distress, axis_b_sponsor_capital, calibration_stats, live_watchlist, recording_offices, holdout_violation_coverage, holdout_replication, capture_spotcheck, crm_handoff, followup_sibling_sale, recording_office_fix, threshold_sweep
[PASS] 3.3 HTTP budget: 224 of 300 requests used (logs/http_ledger.tsv)
[PASS] 4.1 signal_A and B2 rebuilt from raw evidence: 0 mismatches when Axis A counts and signal_A are rebuilt from feature_events and B2 from financing age, over 350 primary and 1020 held-out buildings
[PASS] 4.2 kill-test statistics recomputed: 13 triggers: 2x2 counts, lift + Katz CI, odds ratio + Woolf CI, Fisher p, Bayes P(sale), verdicts, Holm p and the Mantel-Haenszel OR all match calibration_stats to 1e-9 relative
[PASS] 4.3 held-out replication recomputed: 9 triggers on 437 held-out SOLD / 583 controls match replication_stats to 1e-9 relative
[PASS] 4.4 every reported statistic matches the brief and the HTML: 13 results rows, 9 replication rows, the verdict table, the Bayes worked example, the MH odds ratio and the 4 HTML scorecard tiles rebuilt from the recomputed values appear verbatim
[PASS] 4.5 held-out coverage correction recomputed: 9 replicated triggers rebuilt with and without the filings dated before 2023-07-05: 0 held-out evidence rows come from the added days, 0 triggers changed; replication_coverage_fix and the brief agree
[PASS] 4.6 post-hoc follow-up recomputed (held-out only): 632 linkage-valid held-out buildings (97 SOLD / 535 controls, none from the primary sample); every link uses a non-quarantined key; the deed list holds every ACRIS DEED >= $1M, under any recording office, on a linked sibling (245), and the 70 in-window sibling-deed rows are rebuilt from it and the links; 2x2 counts, statistics and the Addendum A decision (NOT SUPPORTED, lift 1.29x, p 0.4865) match followup_stats, and the table rows and the B1-unchanged line appear in the brief and the HTML
[PASS] 4.7 recording-office correction recomputed (as first reported and corrected): the first run's view (office 1 for Manhattan lots, offices 2-5 elsewhere) is confirmed by its own cached pulls for the 20 in-window sibling-deed rows outside Manhattan; Axis B2 from office-1 history and the sibling-deed flags rebuilt both ways match; all 15 rows of recording_office_fix (counts, lift + CI, p, verdicts) and the 12 flag-change counts recompute, and no trigger outside the table changed; the primary and held-out 'as first reported' values equal the first committed results (bfcc56f); the rows, the verdict sentence (1 verdict change, 0 of them primary) and the follow-up's 1.95x -> 1.29x appear in the brief, the HTML and PREREGISTRATION.md
[PASS] 4.8 post-hoc sweep recomputed (75 cells, 10,000 shuffles, one held-out test per axis): all 75 cells of sweep_grid (counts, lift + CI, odds ratio + CI, Fisher p, z, labels, eligibility) recompute from the features checked in 4.1 and the ACRIS rebuild of 2.6; the 8 cells that repeat a pre-registered rule equal it on both samples; the family-wise p of all 62 eligible cells recomputes from 10,000 label shuffles (maxT per axis); the winners (A A2:sum>=3, 1.36x held out, FAIL (KILL); B2 B2a:[4,10], 1.38x held out, FAIL (KILL)) and their one held-out test (counts, lift + CI, p, verdict, Holm, known row) recompute and match the replication rows they repeat; sweep_grid.csv is the table with 9 all-zero cells blanked; the 12 claims the text makes hold, and the brief and the HTML quote these numbers
[PASS] 5.1 CRM handoff rows: crm_handoff.csv = table crm_handoff: 617 rows x 57 columns; 587 historical (every eligible sale in the frame, once) + 30 live; BBLs unique and 10-digit
[PASS] 5.2 CRM columns left blank: 11 fill-in columns present, 0 non-blank cells
[PASS] 5.3 CRM signal columns match the features: 0 mismatches with features / holdout_features (signal_A, counts, refi wall, signal date present iff fired); 130 flagged and 457 unflagged sales; all 30 live rows fired
[PASS] 5.4 public-credit column is yes / no only: all 13 bkrea.com pages read (HTTP 200) and the matcher finds the known 500 Columbus Ave deal; historical rows: 1 yes / 586 no (500 Columbus Avenue); agrees with the 20-row spot-check; blank on live rows
[PASS] 5.5 framing: a non-match is never called a missed lead: in the brief, the dictionary and the HTML, the two banned labels for a non-match occur only in negated form
[PASS] 5.6 data dictionary covers the file: all 57 columns are defined in CRM_HANDOFF.md and its row counts match the CSV
[PASS] 6.1 root deliverables byte-identical: 10 root files match the SHA-256 baseline taken before any calibration code ran; git diff against 7979ae4 is empty for them, and no path outside calibration/ changed
RESULT: ALL 32 CHECKS PASSED
```
<!-- VERIFY_OUTPUT_END -->
