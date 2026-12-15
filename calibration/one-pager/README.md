# calibration/one-pager/: the one-page brief for BKREA

A single page for Bob Knakal and BKREA that pulls the tested results, the CRM hand-off file and the retail-anchor
screen out of this repository. Every figure on it is bound to a value recomputed from the source data by
`verify_one_pager.py`.

| File | What it is |
|---|---|
| `ONE_PAGER.md` | The source text. Edit this, then rebuild and verify. |
| `one_pager.pdf` | The print version: one US Letter page, fonts embedded. Send this one. |
| `one_pager.html` | The same page as a self-contained web page (prints to one page; follows light or dark mode on screen). It asks for the Inter font and falls back to Helvetica or Arial, so a machine without Inter may print it slightly differently; the PDF is the master. |
| `build_one_pager.py` | Renders the markdown to the HTML, then prints the PDF with headless Chrome or Chromium. |
| `verify_one_pager.py` | The gate: exit code 0 only if every check passes. Zero network calls. |
| `acris_recheck.py`, `data/raw/` | A fresh pull of the ACRIS Legals, Master and Parties records for the radar's 13 lots (21 responses, each with its URL, Last-Modified header and SHA-256 in `data/raw/index.tsv`). RESEARCH_MEMO.md reported these figures but did not commit its raw responses; the re-pull reproduces them exactly (1,166 documents, 3,022 party rows, 36 lease records on 9 lots, none naming Starbucks or CVS) and adds the CKMR deed. |

## Run

```
python3 build_one_pager.py      # ONE_PAGER.md -> one_pager.html -> one_pager.pdf (needs: pip install markdown; Chrome)
python3 verify_one_pager.py     # the gate
python3 acris_recheck.py replay # print the ACRIS facts from data/raw/ (zero network); "live" re-pulls anything missing
```

`verify_one_pager.py` needs duckdb (as the rest of `calibration/`), plus pypdf or poppler's `pdfinfo` for the page
count; the check that the PDF shows the HTML's numbers uses poppler's `pdftotext` and is reported as skipped without it.

## What the gate checks

1. **Sources:** the ACRIS re-pull reads back byte-identical to its index; nothing outside this folder differs from
   1fc977d (the calibration branch head this builds on), so the radar, the research memo and the calibration files are
   exactly as delivered; the pre-registration commit and the kill-test thresholds match the code.
2. **Every figure:** 43 claims, each a pattern on the page whose numbers must equal values recomputed from
   `calibration.duckdb`, `crm_handoff.csv`, `CRM_HANDOFF.md`, `PREREGISTRATION.md`, the constants in `common.py`,
   `stage4_stats.py` and `stage9_sweep.py`, `radar.duckdb` and `pipeline.py`, the ACRIS re-pull and git. Then every
   numeric token on the page must sit inside one of those claims or be a reference to a listed source.
3. **Framing rules:** no "missed lead", "capture gap", cushion or miss-rate language and no percentages; the
   public-credit column is labeled only "Publicly credited to BKREA (yes/no)"; the CKMR line says it is a name match
   only; the Tier B #1 lot (which rests on the comarea fallback) is not named; nothing is described as passing.
4. **Outputs:** the HTML is the current render of the markdown, the PDF is one Letter page, and the PDF's numbers are
   the HTML's.

The folder sits inside `calibration/` because that module's own gate (`verify_calibration.py`, check 6.1) requires
that nothing outside `calibration/` changes; with the one-pager here, all 32 of its checks still pass, and the radar's
`verify.py` still passes.

## Gate output (`python3 verify_one_pager.py`)

<!-- VERIFY_OUTPUT_START -->
```
verify_one_pager.py - BKREA one-pager gate (zero network calls)
[PASS] 1.1 ACRIS re-pull read back intact: 21 saved responses, each matched to its SHA-256 in data/raw/index.tsv; 0 network calls
[PASS] 1.2 existing deliverables untouched: nothing outside calibration/one-pager/ differs from 1fc977d (radar, memo and calibration files as delivered)
[PASS] 1.3 pre-registration commit: PREREGISTRATION.md was first added in 0655eea, an ancestor of HEAD
[PASS] 1.4 kill-test thresholds: code matches the pre-registration: PREREGISTRATION.md and stage4_stats.py: pass at lift >= 2.5, p < 0.05, 10+ triggered; fail below 1.5x
[PASS] 2.01 byline month = the data's observation month
[PASS] 2.02 every '$1M+' is the pre-registered $1M floor
[PASS] 2.03 every '4 to 10 / 4-10 years' is the refinancing band
[PASS] 2.04 every '15 years' is the long-hold cut
[PASS] 2.05 bottom line: held-out sample size
[PASS] 2.06 bottom line: held-out lifts of building distress and the refinancing wall, both positive at p < 0.05
[PASS] 2.07 bottom line: no signal cleared the pass bar
[PASS] 2.08 universe: every eligible sale, price band, classes, recording window
[PASS] 2.09 primary and held-out samples
[PASS] 2.10 pass bar as pre-registered
[PASS] 2.11 observation window in days and months
[PASS] 2.12 table header sample sizes
[PASS] 2.13 Axis A row (rule, primary and held-out lift and p, verdicts)
[PASS] 2.14 Axis B2 row
[PASS] 2.15 Axis B1 row
[PASS] 2.16 A + B row
[PASS] 2.17 refinancing-wall row (exploratory)
[PASS] 2.18 long-hold row (exploratory, wrong-signed in both samples)
[PASS] 2.19 'fails held out' threshold
[PASS] 2.20 post-hoc sweep: grid size, best distress rule held out, family-wise p
[PASS] 2.21 sponsor test sample, and why it is small
[PASS] 2.22 CRM file shape, key and dictionary
[PASS] 2.23 historical rows, flagged / unflagged, and the public columns named
[PASS] 2.24 live rows and their filing window
[PASS] 2.25 blank CRM columns, outcome values, and the 8 sales listed separately
[PASS] 2.26 publicly credited to BKREA: count, address, price, month, pages read
[PASS] 2.27 offer: set on the primary sales, confirm on the held-out
[PASS] 2.28 closures cited, Tier A count, and the screen's size filter
[PASS] 2.29 Tier A: 125 Chambers St is a hotel lot
[PASS] 2.30 Tier A: 125 St. Marks Pl sits on lot 131 Avenue A, a 30-unit walk-up
[PASS] 2.31 Tier A: 50 Lexington Ave is a co-op
[PASS] 2.32 closure sanity check (not significant)
[PASS] 2.33 ACRIS lease records on the 13 ranked lots (re-pull)
[PASS] 2.34 CKMR name match: 500 Columbus seller and the 2018 deed of the #7 CVS lot to its current owner
[PASS] 2.35 repository branch named in the sources
[PASS] 2.36 ACRIS currency (re-pull good-through date)
[PASS] 2.37 PLUTO version
[PASS] 2.38 pre-registration commit
[PASS] 2.39 sweep shuffles
[PASS] 2.40 bkrea.com fetch date
[PASS] 2.41 permutation draws
[PASS] 2.42 closure list publication date
[PASS] 2.43 ACRIS re-pull: lots and date
[PASS] 2.44 references resolve: 9 sources listed in order; every one cited, every citation listed
[PASS] 2.45 section numbers run 1, 2, 3, 4: headings numbered ['1', '2', '3', '4']
[PASS] 2.46 every number on the page is bound to a checked source value: 139 numeric tokens on the page, 139 covered by the 43 claims above or by a source reference
[PASS] 3.1 no 'missed lead', 'capture gap', cushion or miss-rate language: the public-credit column is described only as yes/no
[PASS] 3.2 no percentages (no rate or bound on BKREA's results)
[PASS] 3.3 public-credit label is exactly 'Publicly credited to BKREA (yes/no)'
[PASS] 3.4 CKMR link is presented as a name match only
[PASS] 3.5 Tier B #1 (rests on the comarea fallback) is not named: its BBL, owner and addresses do not appear
[PASS] 3.6 verdicts stated as delivered: nothing passed: calibration_stats, replication_stats and sweep_winners hold no PASS
[PASS] 4.1 one_pager.html is the current render of ONE_PAGER.md
[PASS] 4.2 one_pager.pdf is one US Letter page: 1 page(s), (612, 792) pt
[PASS] 4.3 the PDF shows exactly the HTML's numbers: 142 numeric tokens in each (the HTML's, plus the numbered list's 3 markers)
RESULT: ALL 59 CHECKS PASSED
```
<!-- VERIFY_OUTPUT_END -->
