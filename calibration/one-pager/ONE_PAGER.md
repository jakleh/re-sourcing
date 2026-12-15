# Do public filings flag Manhattan sales early? A tested answer for BKREA

Prepared by Jake for Bob Knakal, BKREA · December 2026 · Public data only; every figure is checked by script against its source [1]

**Bottom line.** Public filings flag Manhattan sellers early, but weakly. On 437 sales the analysis had never seen, buildings with distress filings, or with their last $1M+ financing 4 to 10 years old, were about 1.35 to 1.38 times as likely to sell; no signal cleared the 2.5x bar set before the test. That can order a call list; it cannot find deals on its own. What BKREA knew about each sale is in BKREA's records, and the file below is built to join them.

## 1. The test

The 587 Manhattan multifamily and mixed-use sales (classes C, D, S) of $3M to $30M recorded January 2025 to October 2026 [2]. 150 were compared with 200 matched unsold buildings, then the other 437 with 583 fresh controls as a held-out check. Definitions and the pass bar (lift 2.5x or more, p < 0.05, 10+ flagged buildings) were fixed in writing before any result [3].

| Signal, counted 180 to 545 days (6 to 18 months) before the sale | First 150 sales | 437 held out | Result |
|---|---|---|---|
| Building distress: 1+ hazardous filing, or 3+ ECB, DOB-hazard, HPD-C | 1.58x (p 0.061) | 1.35x (p 0.024) | Weak; fails held out |
| Capital pressure: $1M+ financing 4-10 yrs old, or no $1M+ deed in 15 yrs | 0.93x | 0.98x | Fail |
| Sponsor spillover: distress or a $1M+ deed at the sponsor's other buildings | 0.48x (38 sales) | not re-run | Fail |
| Building distress plus either of the two above | 1.01x | not re-run | Fail |
| Exploratory: refinancing wall alone ($1M+ financing 4-10 yrs old) | 1.84x | 1.38x (p 0.0002) | Fails held out |
| Exploratory: no $1M+ deed in 15 yrs, alone | 0.76x | 0.88x | Long holds sold less |

Lift = share of sold buildings flagged ÷ share of unsold buildings flagged; "fails held out" means under the 1.5x floor [4]. A sweep of 75 cut points and combinations found nothing better than the original rules: the best distress rule read 1.36x held out and did not beat chance across the search (family-wise p 0.24) [5]. The sponsor test linked only 38 sales because HPD keeps only current registrations, which mostly name the buyer [4].

## 2. A file BKREA can load today, without me

`crm_handoff.csv`: 617 rows keyed on the 10-digit BBL, with a dictionary of all 57 columns [6].

- **587 sales**, 130 flagged and 457 not: price, date, ACRIS document ID, buyer, seller, current HPD owner, head officer and managing agent, last $1M+ financing, flag date and a dated list of every filing counted.
- **30 unsold buildings flagged now**, on filings from December 2025 to December 2026. Exploratory, since no signal passed.
- **11 blank columns for BKREA:** CRM ID, first CRM record, date first aware, owner contacted and date, pitched and date, outcome (won, lost, passed, never aware, unknown), lost to, pass reason, notes. 8 sales filed under other ACRIS offices are listed separately.
- **Publicly credited to BKREA (yes/no):** yes for 1 of 587, 500 Columbus Avenue ($28.0M, July 2026). It records only whether the address appears on 13 public bkrea.com pages, not whether BKREA knew of a deal [7].

## 3. What I'd send back once those columns are filled

The same statistics on BKREA's own outcomes, with the rule set on the 150 sales and confirmed on the 437 [6]:

1. Each sale BKREA did not handle, split into never saw it, pitched and lost (to whom), or passed, flagged against unflagged.
2. Head start: date first aware minus the date the flag fired.
3. Whether flags add buildings not already in the CRM, and the win rate when BKREA pitched.

How many flagged sales BKREA never saw then becomes a count from its own records, not an estimate.

## 4. Retail anchor screen (Starbucks and CVS landlords)

- Of the 7 Manhattan Starbucks on the September 2026 closure list, 3 passed the screen's filters (private owner, not a condo, under 250,000 sq ft): 125 Chambers St (hotel), 125 St. Marks Pl (lot 131 Avenue A; 30-unit walk-up) and 50 Lexington Ave (185-unit co-op) [8]. Closed stores were not significantly nearer another Starbucks than open ones (p = 0.358) [8].
- On the 13 ranked lots, ACRIS holds 36 lease records on 9 lots, and none names Starbucks or CVS, so lease terms have to come from owners [9].
- A name match only: CKMR Corporation, the ACRIS seller at 500 Columbus Ave, deeded the CVS lot at 2835 Broadway (#7 on the screen) to its current owner, recorded June 6, 2018. Same name; not confirmed as the same company [9].

---

**Sources.** [github.com/jakleh/re-sourcing](https://github.com/jakleh/re-sourcing/tree/claude/project-thread-8c9bjg), branch claude/project-thread-8c9bjg. [1] `calibration/one-pager/verify_one_pager.py`. [2] NYC Open Data: ACRIS Master, Legals, Parties (through November 30, 2026); PLUTO 26v3; `calibration/crm_handoff.csv`. [3] `calibration/PREREGISTRATION.md`, commit 0655eea. [4] `calibration/calibration.duckdb`: `calibration_stats`, `replication_stats` (DOB ECB, DOB and HPD violations; HPD registrations; ACRIS). [5] `sweep_grid`, `sweep_winners` (10,000 label shuffles). [6] `crm_handoff.csv`, `CRM_HANDOFF.md`. [7] bkrea.com pages fetched December 14, 2026; match on bkrea.com/press. [8] `radar.duckdb`: `tier_a_out`, `sanity_check` (20,000-draw permutation test); closure list: [The Sun Papers, September 27, 2026](https://thesunpapers.com/2026/09/27/starbucks-to-permanently-close-25-stores-across-new-jersey-pennsylvania-and-new/). [9] ACRIS re-pull for the 13 lots, December 14, 2026 (`calibration/one-pager/data/raw`).
