# Pre-registration: signal definitions, thresholds and decision rules

Written and committed **after** cohort construction and entity resolution (Stages 1-2) and **before** any
Axis A / Axis B feature was computed for a SOLD or UNSOLD building (Stage 3) or any SOLD-vs-UNSOLD
comparison was run (Stage 4). The git commit that adds this file precedes the commit that adds the
features and statistics; `verify_calibration.py` checks that `stage4_stats.py` reads every threshold from
`common.py` constants that match this file. Nothing below may be changed after Stage 4 runs; any later
idea is reported as exploratory, never as a verdict.

## Observation window (anti-lookahead)

For every building with reference date `T0` (SOLD: deed `document_date`, else `recorded_datetime`;
UNSOLD: pseudo-T0 drawn with seed 42 from the SOLD T0s), a signal counts only if its date lies in
`[T0 - 545 days, T0 - 180 days]` (both ends inclusive). Signal dates are the date the record became
public: ECB/DOB `issue_date`, HPD `novissueddate`, ACRIS `recorded_datetime`. Axis B2 history uses
only ACRIS documents recorded on or before `T0 - 180 days`.

## Analysis populations

* **P_all** (all 350 cohort buildings): Axis A, Axis B2.
* **P_link** (buildings whose HPD registration is valid at T0): Axis B1, combined B, A AND B.
  SOLD buildings qualify only when the HPD registration reflects the seller (owner name equals the
  ACRIS grantor, or no owner name equals the grantee and the registration was last filed before T0).
  UNSOLD buildings qualify when HPD-registered. A linkage-valid building with no siblings has B1 = 0.

## Axis A - building distress (own BBL)

| feature | definition |
|---|---|
| `dob_ecb_count_win` | DOB ECB violations (6bgk-3dad), any severity, `issue_date` in window |
| `ecb_class1_swo_win` | ECB violations with `severity = 'CLASS - 1'`, or "STOP WORK" in `violation_description` / `section_law_description1` |
| `dob_haz_viol_win` | DOB violations (3h2n-5cm9) with `violation_type_code` in IMEGNCY, EGNCY, UB, COMPBLD, FISPHAZ |
| `dob_hazardous_count_win` | `ecb_class1_swo_win + dob_haz_viol_win` |
| `hpd_class_c_win` | HPD Class C violations (wvxf-dwi5), `novissueddate` in window |
| `severe_total_win` | `dob_ecb_count_win + dob_haz_viol_win + hpd_class_c_win` |
| **`signal_A`** | `dob_hazardous_count_win >= 1` OR `severe_total_win >= 3` (the spec's example threshold, adopted verbatim) |

## Axis B1 - sponsor cross-portfolio spillover (P_link)

Siblings: other buildings (any borough) sharing a sponsor key with the subject, where a key is an HPD
`HeadOfficer` (person name + business street address) or `Agent` (the managing-agent contact type; agent
organization, or the person when the organization is the owner LLC itself, + business street address).
Keys covering more than 50 buildings are quarantined in `high_cardinality_managers` and never link.

* `sibling_distress_win`: any sibling whose own Axis A trigger (same definition, sibling's records) fires
  inside the **subject's** window.
* `sibling_deed_win`: any sibling with an ACRIS `DEED` of at least $1M recorded inside the subject's window.
* **`signal_B1`** = `sibling_distress_win` OR `sibling_deed_win`.

## Axis B2 - capital / hold pressure (P_all), as of `obs = T0 - 180 days`

* Financing event: ACRIS `MTGE`, `M&CON` or `AGMT` (class "MORTGAGES & INSTRUMENTS"; AGMT carries NY
  consolidation/extension agreements) of at least $1M. `mtge_age_years` = years from the most recent
  financing event recorded on or before obs (search back to 2014-01-01) to obs.
* `refi_wall` = `4 <= mtge_age_years <= 10`.
* `hold_years` = years since the most recent `DEED` of at least $1M recorded on or before obs (search
  back to 2009-01-01; censored if none).
* `long_hold` = no `DEED` of at least $1M recorded in the 15 years before obs.
* **`signal_B2`** = `refi_wall` OR `long_hold`.

## Primary triggers (4 tests)

1. `A` = signal_A (P_all)
2. `B1` = signal_B1 (P_link)
3. `B2` = signal_B2 (P_all)
4. `A AND B` with `B = B1 OR B2` (P_link)

## Statistics (Stage 4)

With `a` = SOLD triggered, `b` = SOLD not, `c` = UNSOLD triggered, `d` = UNSOLD not:

* SOLD rate `r1 = a/(a+b)`, UNSOLD rate `r0 = c/(c+d)`.
* **Relative lift** `= r1 / r0`; 95% CI by the Katz log method.
* **Odds ratio** `= (a*d)/(b*c)`; 95% CI by the Woolf logit method. If any cell is 0, both lift and OR
  (point and CI) use the Haldane-Anscombe +0.5 correction, flagged in the output.
* **Fisher's exact test**, two-sided (`scipy.stats.fisher_exact`).
* **Bayes-adjusted annual sale probability** at base rate `pi = 0.02`:
  `P(sale | trigger) = r1*pi / (r1*pi + r0*(1-pi))` and
  `P(sale | no trigger) = (1-r1)*pi / ((1-r1)*pi + (1-r0)*(1-pi))`.
* Holm-adjusted p-values across the 4 primary tests are reported alongside (secondary).

## Kill-test decision rule (per primary trigger)

* **PASS**: lift >= 2.5 AND Fisher p < 0.05 AND at least 10 triggered buildings (`a + c >= 10`).
* **FAIL (KILL)**: lift < 1.5 (including lift below 1).
* **WEAK / MIXED**: everything else (lift 1.5-2.5, or lift >= 2.5 with p >= 0.05 or fewer than 10 triggered).

## Secondary analyses (exploratory, never verdicts)

Components (`ecb_class1_swo_win >= 1`, `severe_total_win >= 3`, `hpd_class_c_win >= 1`, `refi_wall`,
`long_hold`, `sibling_distress_win`, `sibling_deed_win`), `A AND B2` on P_all, a MTGE-only variant of
`refi_wall`, and a Mantel-Haenszel odds ratio for `A` stratified by building-size tercile.

## Live watchlist rule (Stage 5)

Observation date 2026-12-14, filings dated 2025-12-14..2026-12-14 (the same 365-day span as the
calibration window; a sale would then be expected 180-545 days out). Universe: Manhattan C*/D*/S* lots
passing the same hygiene filters, inside the SOLD size band, not in either cohort, with no `DEED` of at
least $1M recorded since 2024-07-01. Rank by the PASS trigger with the highest lift; if no primary
trigger passes, use the non-FAIL trigger with the highest lift, or Axis A if all fail, and label the
list **Exploratory / Unvalidated**. Within the triggered set, order by `dob_hazardous_count +
severe_total` (descending), then BBL.

---

## Addendum A (2026-12-14, post-hoc follow-up; written and committed before any held-out sponsor data was pulled)

**Why this exists.** The primary Axis B1 test failed in the "wrong" direction (lift 0.48x: sponsor spillover went with
*fewer* sales). After seeing that, Jake proposed a reading: an owner who recently sold another building has cash and is
less likely to sell this one. Because the hypothesis was formed after seeing the in-sample result, it is tested here only
on data the analysis has not used for sponsor links, with the rule fixed in advance. Nothing in this addendum changes the
primary B1 verdict (FAIL (KILL)), which stands.

**Already known when this was written (in-sample, all previously reported).** B1 = 0.48x (8/38 SOLD vs 81/184 UNSOLD).
Its components: sibling distress 0.49x (8/38 vs 79/184); sibling deed 1.45x (3/38 vs 10/184, Fisher p 0.4704). So the
in-sample sibling-deed component pointed the other way; the negative B1 result came from sibling violations.

**Hypothesis H-S.** A recent sale of a sibling building lowers the chance that the subject building sells: lift < 1.

**Population.** The held-out replication set only: the 437 SOLD buildings not in the primary sample and their 583 matched
controls (same windows, same pseudo-T0s). The 150 / 200 primary sample is not used. Buildings qualify under the Stage 2
linkage rule, unchanged: a SOLD building only if its current HPD registration reflects the seller (an owner name equals
the ACRIS grantor on the T0 deed, or no owner name equals the grantee and the registration was last filed before T0); a
control if it is HPD-registered.

**Siblings.** Built with the Stage 2 procedure, unchanged: sponsor keys are HPD `HeadOfficer` person + business street
address, or `Agent` organization (the person, when the organization is the owner LLC itself) + business street address;
a citywide search of HPD contacts sizes each key; keys covering more than 50 buildings (by exact key, or by name at any
address) are quarantined and never link. A sibling is any other BBL, in any borough, that shares a non-quarantined key.

**Trigger `sibling_sale_win`.** At least one sibling has an ACRIS `DEED` of at least $1M recorded inside the subject's
window `[T0 - 545 days, T0 - 180 days]`. Sibling violations are not used.

**Statistics.** As in the main pre-registration: 2x2 table, lift with Katz 95% CI, odds ratio with Woolf 95% CI (Haldane
+0.5 if any cell is 0), two-sided Fisher exact test.

**Decision rule (fixed now).**
* **NOT TESTABLE**: fewer than 10 linkage-valid held-out SOLD buildings, or fewer than 10 triggered buildings (`a + c < 10`).
* **SUPPORTED** (usable as a negative signal): lift <= 0.40 (the mirror image of the 2.5x pass bar), Fisher p < 0.05.
* **DIRECTION CONFIRMED, WEAK**: lift < 1 and Fisher p < 0.05, but lift > 0.40.
* **NOT SUPPORTED**: anything else (lift >= 1, or p >= 0.05).

**Secondary, descriptive (fixed now).** HPD keeps only each building's current registration, so a sibling the sponsor
sold is usually re-registered by its buyer and drops out of the sponsor's cluster. A deed on a still-linked sibling is
therefore often the sponsor *buying*, not selling. Each sibling deed in a window is classified with ACRIS Parties against
the owner names on the sibling's current HPD registration, using the Stage 2 name-match rule: **sponsor sold** (an owner
name matches a grantor and none matches a grantee), **sponsor bought** (an owner name matches a grantee), or **unclear**.
The same 2x2, statistics and decision rule are reported for `sibling_sale_by_sponsor_win` (at least one "sponsor sold"
deed in the window) when it has at least 10 triggered buildings; otherwise only the counts are reported.

**Reporting.** The result is reported whatever it is, with the number of linkage-valid buildings, the number with at
least one sibling, and the triggered counts, as a labeled post-hoc follow-up in `CALIBRATION_BRIEF.md`.

## Note added after the Addendum A test ran (2026-12-14)

This note changes no rule above; it makes the Addendum A heading more precise. The heading says the addendum was
committed "before any held-out sponsor data was pulled". Two held-out inputs had in fact been pulled earlier, for the
CRM handoff file (commit bfcc56f): the current HPD contacts (owner, head officer and managing-agent names) of the 437
held-out sold buildings, and the ACRIS Parties of their sale deeds. The CRM file showed each sale's
`hpd_registration_reflects` label, so the number of held-out sales that could be linked (97) was visible when the
addendum was written. Nothing that links a held-out building to its siblings had been pulled: the controls' HPD
contacts, the citywide search for held-out sponsor names, the sibling registrations, the other-borough sibling legals and
the parties of every sibling deed were all requested after commit 7e99860 (timestamps in `logs/http_ledger.tsv`;
`verify_calibration.py` checks them). The deed records themselves come from ACRIS Master tables: the Stage 1 table
(recording office 1, pulled for the cohort build; it holds most deeds citywide) and the other-office table described
below. A deed record does not say which buildings are siblings.

**Recording-office correction (2026-12-14, after the test first ran).** ACRIS Master's `recorded_borough` is the office
a document was recorded in, not the property's borough. The first run read Manhattan sibling deeds, and every sampled
building's own deeds and mortgages, from office 1 only, and other-borough sibling deeds from offices 2-5 only. One
request (`acris_master_other_offices`) added every other office, and the whole pipeline was re-run with the same rules.
The Addendum A test first gave 1.95x (p = 0.1453) and now gives 1.29x (p = 0.4865); the decision, NOT SUPPORTED, is the
same. No rule, threshold or window above changed, and no primary verdict changed; table `recording_office_fix` lists
every affected number as first computed and as corrected.
