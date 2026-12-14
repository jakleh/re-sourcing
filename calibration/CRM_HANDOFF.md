# CRM handoff: public-record signal file for a brokerage CRM

**File:** `crm_handoff.csv`: 617 rows x 57 columns, UTF-8, comma-separated, one header row. Built 2026-12-14 from NYC public records and public bkrea.com pages only. It holds no BKREA data, and nothing in this repo is computed from the blank CRM columns.

**Why it exists.** Public records show which buildings sold and which had distress filings first. They cannot show what a brokerage knew. Whether a sale BKREA did not handle was (1) never on its radar, (2) pitched and lost, or (3) passed on by choice is only in BKREA's own records. This file lines up each sale with its public signals so those three cases can be counted in any CRM, spreadsheet or AI tool, without this repo.

## Rows

| `row_type` | Rows | What they are |
|---|---|---|
| `historical_sale` | 587 | Every Manhattan multifamily or mixed-use (building class C, D, S) sale of $3M-$30M recorded 2025-01-01 to 2026-10-31 that passed the hygiene filters, one row per building, flagged or not (8 more sales filed under another ACRIS recording office are listed under *Known gap* instead). 130 have `signal_A_fired` = yes; the other 457 are the comparison group. 150 were the kill-test sample and 437 the held-out check (`analysis_sample` = primary / holdout). |
| `live_watchlist` | 30 | Unsold buildings ranked by building-distress filings in the 12 months to 2026-12-14. **Exploratory / Unvalidated:** the signal did not pass the kill-test. |

Historical rows are sorted by sale date, newest first, flagged and unflagged together; live rows follow by rank.

## How to join

- **Key: `bbl`**, 10 digits: borough (1 = Manhattan), 5-digit block, 4-digit lot; also split into `borough_code`, `block`, `lot`. Each BBL appears once. Keep it as text. If the CRM stores addresses only, convert them to BBL first (NYC GeoSearch or PLUTO) rather than matching address strings.
- **Owners are a secondary match.** `seller_acris`, `buyer_acris`, `hpd_owner`, `hpd_head_officer` and `hpd_managing_agent` are names as recorded, spelling variants included. Treat a name match as a candidate to confirm.
- `tax_lots_on_deed` above 1 means one deed, and one price, covered several lots.

## Pre-filled columns (public records)

| Column | Meaning |
|---|---|
| `row_type`, `bbl`, `borough_code`, `block`, `lot` | Row kind and tax-lot key |
| `address`, `zipcode`, `bldgclass`, `bldgarea_sqft`, `residential_units`, `year_built` | PLUTO 26v3 attributes (current) |
| `current_owner_pluto` | PLUTO's current owner; for a sold building this is usually the buyer |
| `analysis_sample` | primary (the 150-sale kill-test sample) or holdout (the 437-sale replication); blank on live rows |
| `sale_date`, `sale_date_source` | Deed document date (the analysis date, T0); recorded date if the document date was invalid |
| `recorded_date`, `sale_price`, `acris_document_id` | ACRIS recording date, deed amount and document ID |
| `tax_lots_on_deed` | Whole tax lots conveyed by the same deed |
| `seller_acris`, `buyer_acris` | ACRIS grantor and grantee names; several parties are separated by " \| " |
| `transfer_notes` | Referee's (foreclosure) deed, Fannie Mae / Freddie Mac party, HDFC party, or multi-lot deed |
| `signal_A_fired` | yes / no. Building distress: at least 1 hazardous filing (ECB Class 1 or stop-work; DOB IMEGNCY, EGNCY, UB, COMPBLD, FISPHAZ) or at least 3 violations in total (DOB ECB of any class + DOB hazardous + HPD Class C) inside the window |
| `signal_window_start`, `signal_window_end` | Historical rows: sale date minus 545 days to sale date minus 180 days, so filings in the last 180 days before a sale are deliberately not counted. Live rows: 2025-12-14 to 2026-12-14 |
| `signal_date` | Date of the filing that first made `signal_A_fired` true, counting from the window start; blank if it never fired |
| `days_signal_to_sale` | `sale_date` minus `signal_date`, in days |
| `first_filing_in_window`, `last_filing_in_window` | First and last counted filing, fired or not |
| `hpd_class_c_in_window`, `dob_ecb_in_window`, `dob_hazardous_in_window` | Counts of HPD Class C violations, DOB ECB violations and hazardous filings in the window |
| `signal_evidence` | Every counted filing: date, source, class or type, and record ID (ECB violation number; DOB Violations record `isn_dob_bis_viol`; HPD building ID) |
| `refi_wall_4_10y`, `last_financing_date`, `financing_age_years_at_window_end` | Exploratory, not a tested signal: the last ACRIS mortgage, consolidation or extension of $1M+ on or before the window end, and whether it was 4-10 years old |
| `hpd_owner`, `hpd_head_officer`, `hpd_managing_agent` | From the building's current HPD registration (the managing agent is HPD contact type `Agent`) |
| `hpd_registration_reflects` | Whose registration that is. HPD keeps only the current one: for 312 of the 587 sold buildings the owner name already matches the buyer, and 84 more were re-registered after the sale |
| `hpd_registration_ids` | HPD registration IDs |
| `live_rank`, `live_label`, `live_notes` | Live rows: rank, "Exploratory / Unvalidated", and flags such as HDFC co-op or a lender-named owner |
| `publicly_credited_to_bkrea`, `bkrea_page_match` | Historical rows: yes if the address appears on one of the 13 public bkrea.com pages fetched 2026-12-14, with the page. Most sales-record pages load their deal lists through a third-party script and expose no addresses, so a "no" is not a missed lead. 1 yes: 500 Columbus Avenue (https://bkrea.com/press, signal_A did not fire) |

## Columns for BKREA to fill (left blank)

| Column | Fill with | Values |
|---|---|---|
| `crm_property_id` | Your CRM's ID for the building, for re-joining | any |
| `crm_first_record_date` | First date the building or its owner appears in your CRM | YYYY-MM-DD; blank if not in the CRM before the sale (historical) or not in it now (live) |
| `date_first_aware` | First date you knew this owner might sell (call note, owner inquiry, market talk) | YYYY-MM-DD; blank if not before the sale (historical) or not yet (live) |
| `owner_contacted` | Logged outreach to the owner about this building, before the sale (historical) or to date (live) | yes / no |
| `first_owner_contact_date` | Date of that first outreach | YYYY-MM-DD |
| `pitched` | You delivered a BOV, proposal or listing pitch | yes / no |
| `pitch_date` | Date of the first pitch | YYYY-MM-DD |
| `outcome` | What happened (definitions below) | historical: won, lost, passed, never_aware, unknown. Live: open, then won, lost or passed |
| `lost_to` | Broker that got the assignment, or "direct" if none | text; only when `outcome` = lost |
| `pass_reason` | Why you chose not to pursue it | text; only when `outcome` = passed |
| `crm_notes` | Anything else | text |

`outcome` values: **won**, BKREA brokered the sale. **lost**, BKREA pursued the assignment (contacted the owner about selling, or pitched) and the owner used another broker or sold directly. **passed**, BKREA knew of the opportunity before the sale and chose not to pursue it. **never_aware**, BKREA did not know of the opportunity before the sale closed, even if the building was in its database. **unknown**, the records do not say.

Fill every historical row, flagged or not: the unflagged rows are the comparison group, and the calculations below mean nothing without them. Do not drop or reorder rows.

## What the filled columns make possible (method only; nothing is computed here)

1. **The three-way split.** Count the flagged historical sales by `outcome`: never_aware (never saw it), lost (pitched and lost, with `lost_to`), passed (chose to pass, with `pass_reason`), plus won. Repeat for the unflagged sales as the baseline.
2. **Was it already in the CRM?** The share of flagged sales with `crm_first_record_date` before `signal_date` shows whether the signal would have added buildings to BKREA's database or only re-flagged ones it already tracks.
3. **Head start.** For flagged sales, `date_first_aware` minus `signal_date` in days. Positive values are how far ahead the public filing was; negative values mean BKREA already knew.
4. **Do flags point to deals BKREA did not already see?** A 2x2 table: flagged or not, against aware by `signal_window_end` (`date_first_aware` on or before it) or not. Use the kill-test's statistics (lift, odds ratio, two-sided Fisher exact test); set the rule on the `primary` rows and confirm it on the `holdout` rows.
5. **Capture and win rate.** Won as a share of all sales, and won / (won + lost) when pitched, flagged against unflagged.
6. **Miss rate among flagged sales becomes a count:** never_aware / flagged sales. From public data alone it could be anything from none to every flagged sale not publicly credited to BKREA, which is too wide to use; that is why the brief computes no bound or cushion. With `outcome` filled, no bound is needed.
7. **Live rows are a forward log, not a test.** Record contacts, pitches and outcomes as they happen. At the brief's estimate of about 3.12% a year for a flagged building (which assumes a 2% base rate), 30 buildings imply roughly 0.9 expected sales a year, far too few to confirm or reject the signal.

## Known gap: sales filed under another ACRIS recording office

ACRIS's `recorded_borough` is the recording office a document was filed under, not the property's borough. The sale frame behind this file read office 1 only, so these 8 sales, which pass the same filters (C/D/S, $3M-$30M, recorded 2025-01-01 to 2026-10-31, whole-lot deed, PLUTO hygiene) but were filed under another office, are not in it. They were found after the file was built (2026-12-14). Add them by hand if the CRM tracks them; their signal columns were not computed.

| BBL | Address | Sale date (T0) | Recorded | Price | ACRIS document ID | Office |
|---|---|---|---|---|---|---|
| 1022250038 | 152 Sherman Avenue | 2025-02-27 | 2025-03-31 | $3,600,000 | 2025031200417001 | 3 |
| 1011270007 | 53 West 74 Street | 2026-04-30 | 2026-05-15 | $8,300,000 | 2026050500588001 | 3 |
| 1015680042 | 412 East 89 Street | 2026-06-04 | 2026-06-29 | $4,335,900 | 2026061700841001 | 4 |
| 1010510040 | 414 West 42 Street | 2026-06-15 | 2026-07-27 | $3,500,000 | 2026062700062001 | 4 |
| 1013240022 | 943 2 Avenue | 2026-06-22 | 2026-07-17 | $5,500,000 | 2026070700149001 | 4 |
| 1004500031 | 141 1 Avenue | 2026-07-13 | 2026-07-30 | $3,000,000 | 2026072100433001 | 4 |
| 1021530037 | 556 West 180 Street | 2026-07-30 | 2026-08-12 | $4,650,026 | 2026080900006001 | 4 |
| 1021530040 | 550 West 180 Street | 2026-07-30 | 2026-08-12 | $4,650,026 | 2026080900006001 | 4 |

## Limits

- Public records only. Filings and sales are facts; whether BKREA knew is not, and nothing here guesses it.
- ACRIS history here reads every recording office (corrected 2026-12-14: `refi_wall_4_10y` changed on 15 historical rows and 1 live row; `signal_A_fired` and the other signal columns did not change).
- `signal_A_fired` was WEAK / MIXED in the kill-test: lift 1.58x in-sample (p = 0.0610), 1.35x held out (p = 0.0241). It is a modest association, not a validated lead score.
- HPD contacts are current only, and PLUTO attributes are current (26v3). ACRIS data run through 2026-11-30.
- Full method, statistics and sources: `CALIBRATION_BRIEF.md`.
