# Research Memo: Retail Anchor Lease Mechanics and BKREA Deal Scope

Prepared 2026-12-14 for Jake's call with Bob Knakal (BKREA). Sources were fetched 2026-12-14 between 13:40 and 15:50 UTC. Bracketed numbers match the source list in Jake's brief; [22] to [25] are the ACRIS API endpoints and the radar CSVs on this branch. "Unverified" marks anything that a blocked fetch would have supported. Nothing blocked was filled in from memory.

---

## Executive Summary (60 seconds)

1. **Corporate credit protects the rent, not the store.** If Starbucks Corporation or a CVS entity signed the lease, closing the store doesn't end the rent. The lessee "must continue to pay rent even if permitted to 'go dark'" [5, p.2]. Both chains still book lease costs on stores they close: Starbucks recorded $309.0M of lease costs in restructuring in FY2026 [1, Note 10], and CVS wrote down lease assets for its 2025 closures [2, Item 7]. The landlord's risk sits at three points: the tenant's own exit options, the end of the lease, and a dark storefront that drags on value and refinancing.
2. **The exits are real, and they belong to the tenant.** Starbucks: "Our leases often include options to extend or terminate at our sole discretion" [1, p.56]. CVS: renewal options "are not considered reasonably certain" because CVS "regularly opens or closes stores" [2, Note 1]. Both chains are closing stores now: 516 of Starbucks' 617 company-operated closures in FY2026 came under its restructuring plans [1, p.7], and CVS closed 221 stores in 2025 [2, Item 1].
3. **Not every storefront carries the parent's credit.** In the U.S., Starbucks has 9,974 company-operated and 6,804 licensed coffeehouses [1, pp.7, 9], and at a licensed store the landlord's tenant is the licensee. CVS plans to split into two companies, with the stores going to a new "CVS Pharmacy" in the first half of 2028 [3, Note 10]. Who backs each lease after the split can only be learned from that lease.
4. **The public record shows that a lease exists, never what it pays.** ACRIS indexes document type, parties and dates [11]. A NYC memorandum of lease must state the execution date, term, commencement and termination dates, and any renewal maximum, but rent is not on that list [10]. **On our 13 radar lots, none of the 36 recorded lease documents names Starbucks or CVS** [22][23]. The radar is a ranked call list, not a reading of the lease.
5. **BKREA does sell retail condos, and a ground-floor loss can force a whole-building sale.** Bob brokered a $2.8M standalone retail condo [12] and a $34M retail condo portfolio [13], although both closed years ago (2006 and 2010). BKREA sold 500 Columbus Ave, a $28M mixed-use building with a grocery anchor [15]. BKREA's own Jake Hulsh writes that a vacant ground floor is a "double problem" (lost income plus a wider cap rate), and his worked example puts the value hit at 25 to 35% [20].

---

## Section 1: Lease Mechanics and Corporate Credit (Starbucks vs. CVS)

**Store model and lease terms, from the filings**

| | Starbucks, FY ended Sep 27, 2026 [1] | CVS, FY2025 [2] and Q3 2026 [3] |
|---|---|---|
| U.S. store base | 9,974 company-operated (from 10,047: 220 opened, 293 closed) [p.7]; 6,804 licensed [p.9] | About 9,000 retail locations at Dec 31, 2025 [2, Item 1] and Sep 30, 2026 [3, Note 1] |
| Who the landlord's tenant is | At licensed stores, "Licensees are responsible for operating costs and capital investments"; most licensees are "prominent retailers" [p.8] | More than 7,000 retail stores, about 4% owned [2, Item 2]; about 1,870 pharmacies sit inside other retail chains [2, Item 2]. In ACRIS, CVS lessees appear as subsidiary LLCs such as "CVS ALBANY, L.L.C." [23] |
| Lease term | 8.4-year weighted remaining term [p.75]; signed but not yet commenced leases run 10 to 20 years [Note 10, p.76] | Initial terms "typically ... 15 to 25 years"; 10.0-year weighted remaining term [2, Note 7] |
| Renewal and exit | Options "to extend or terminate at our sole discretion" [p.56] | Renewals "up to five years each", not counted as reasonably certain [2, Note 1] |
| Rent structure | Fixed operating lease costs of $1,944.4M plus variable costs of $1,187.6M; the variable part includes "a percentage of gross sales in excess of specified levels" [pp.56, 75] | Operating lease cost $2,403M plus variable costs of $646M, including "payments based on sales volume" [2, Notes 1 and 7] |
| Remaining obligation | $10,819.7M of undiscounted lease payments [p.76] | $19,387M of operating lease payments [2, Note 7] |
| Closures and lease cost | 266 + 250 closures under the "Back to Starbucks" plans in FY2026 [Note 18, p.86]; $150.4M of North America "ROU lease assets and other lease exit costs" under the FY2026 plans [pp.86–87] | 221 stores closed in 2025; a 2024 impairment "to write down the associated lease right-of-use assets" [2, Items 1 and 7] |

**Fixed rent vs. performance rent.** Both chains pay a fixed base rent plus a sales-linked overage [1, p.56][2, Note 1]. A struggling store therefore shrinks only the overage. Broker sources describe NYC ground-floor retail leases as running 5 to 15 years, with fixed escalations of 2 to 3% a year or step-ups every five years [19, §5]. That is secondary-source context, not lease data.

**How a credit tenant leaves a store** (none of these terms is public for any specific lease):
- **Go dark and keep paying.** The tenant must still pay rent. A common middle ground lets it stop operating "for a specified period of time ... while seeking an appropriate sublet, but not indefinitely" [5, p.2]. Landlords push back because a continuous-operation covenant "preserves the value of the building" [5, p.2]. *Caveat: [5] is an NYLJ article on sale-leasebacks (Fisch and Berg, Feb 18, 2015), not a general go-dark article as the brief's label suggested.*
- **Sublease or assign.** The tenant "continues to remain liable" after subletting [5, p.2].
- **Termination option.** Starbucks discloses that its leases often contain one [1, p.56]. Which of the radar's leases contain one is unknown.
- **Paid exit.** Both chains book lease exit costs and lease-asset write-downs [1, pp.86–87][2, Item 7]. The filings do not separate buyouts from rent that keeps being paid.
- **Bankruptcy rejection.** A tenant can reject a lease under 11 U.S.C. §365 [5, p.2]. This matters little for these tenants today: Starbucks is listed at BBB+/Baa1 [4], a secondary aggregator, since the rating agencies themselves were not fetched.
- **Guarantee nuance.** CVS still guarantees leases on 60 former stores it disposed of in 1995 to 1997 [2, Item 2][3, Note 8]. A guarantee can outlive the business it covered, and with the 2028 split, who guarantees a given lease is a question to ask about that lease.

**When a credit tenant goes dark but keeps paying.** The rent continues and the risk moves to valuation. "A corporate lease does not prevent a store from closing, but it determines who keeps paying rent if it does"; a closing store "may keep paying rent, negotiate an exit, or leave a dark building at lease end" [4]. As a pricing benchmark, the 113 Starbucks single-tenant listings that state a cap rate show a 5.75% median ask (middle half 5.25 to 6.15%), against 4.00% for McDonald's [4]. These are mostly freestanding pads, not Manhattan ground floors, and asking prices, not closed sales. **No fetched source quantifies a discount for a store that is dark but still paying. That remains unknown.**

---

## Section 2: Public vs. Private Lease Visibility in NYC

- **What gets recorded.** DOF's checklist requires a memorandum of lease to include "a date of execution, terms of lease, date of commencement and termination". If renewal rights are included, it must state "the maximum period and date(s) such rights are exercisable" [10, §I]. A copy of the lease goes in with the NYC RPT tax filing [10, §I]. Whether that copy is ever public is **unverified**.
- **What ACRIS Open Data holds.** The Master table's fields are ids, document type, dates, amount, and reel/page numbers [11]. It carries no BBL; the lot comes from the Legals table [22] and the names from the Parties table [23]. ACRIS lease document codes are MLEA (Memorandum of Lease), LEAS (Lease), TERL (Termination of Lease or Memo), ASSTO (Assignment of Lease) and SUBL (Subordination of Lease) [24]. The data is current through 2026-11-30 [11].
- **What stays private.** Rent, escalations, percentage-rent breakpoints, co-tenancy and kick-out clauses, go-dark and termination rights, and guarantees. None of them is an ACRIS index field [11], and the memorandum checklist requires none of them [10].
- **Unverified: the statutes.** NY RPL §291-c and §291-cc could not be fetched (nysenate.gov returned HTTP 403). Any statement about what the statute requires or permits rests on [10] alone.

> **Empirical box: ACRIS check on the radar's 13 lots** (top 10 plus 3 Tier A, run 2026-12-14 [22][23][25])
> - **1,166 documents** are recorded against the 13 lots. **36 are lease-type documents**: 19 LEAS, 11 MLEA, 5 ASSTO and 1 TERL, spread over 9 lots. Four lots have none: 313 W 49 St, 28 W 48 St, 684 Sixth Ave and 226 W 4 St.
> - **None of the 36 names Starbucks or CVS.** Lease documents are recorded for other tenants, including The Gap, Old Navy and McDonald's at 1514 Broadway, Rite Aid at 2835 Broadway in 1995, and wireless carriers.
> - A scan of all 3,022 party rows on those lots finds the chain's name on **6 documents across 4 lots**, every one of them an "Agreement" or "Sundry Misc." record that includes a lender: 684 Sixth Ave (Starbucks; 2009, 2012 and 2014), 1514 Broadway (Starbucks, City National Bank and the owner; dated 2017, recorded 2021), 130 Dyckman (Dyckman Street CVS, L.L.C., 2000) and 2835 Broadway (CVS Albany, LLC with M&T, recorded the same day as the 2018 sale deed). A tenant, landlord and lender on one agreement is typical of a subordination and non-disturbance agreement. **That is an inference; Open Data does not show the document's contents.**
> - **No document on any Tier A lot (the closed stores) names Starbucks, and none records a lease termination.** Whether those leases are still being paid cannot be seen in public data.
> - Citywide, "STARBUCKS%" parties appear on 47 documents, of which only 2 are memoranda of lease and 1 is a lease. "CVS%" parties appear on 198 documents, including 33 memoranda. These are lower bounds because the search matches only names that start with the chain's name.
> - **Relationship flag:** CKMR Corporation, BKREA's seller client at 500 Columbus Ave [15], is the party that deeded radar lot #7 (2833 to 2839 Broadway, CVS) to its current owner on 2018-06-06, and it is also a party with CVS Albany, LLC on the agreement recorded that day [11][22][23]. This is a name match, so confirm it with Bob.

**How to position the radar honestly.** It ranks owners from public facts: the building, the retail share, closures and nearby sibling stores. It cannot see the lease economics. It works as a prioritization filter to pair with BKREA's CRM and owner conversations, not as a substitute for reading the signed lease.

---

## Section 3: Partial-Building Occupancy, Retail Condos and BKREA's Deal Scope

**Evidence from BKREA's own pages**

| Deal | Facts on the page |
|---|---|
| 1176 Second Ave, UES [12] | 3-story retail condo of about 8,300 SF, sold for $2.8M ($337.35/SF) to a user buyer. Closed Aug 22, 2006; posted May 8, 2025 |
| Bleecker St portfolio [13] | $34M ($6,699.51/SF) for 5,075 SF, labeled "Retail Condominium / Retail Portfolio" and described as "six low-rise retail buildings". Closed Dec 1, 2010 |
| 500 Columbus Ave, UWS [15] | $28M, 5-story mixed-use building of 35,300 SF. Gristedes anchors the ground floor and 12 apartments have been vacant for about 30 years. BKREA's Bob Knakal and Jake Hulsh represented the seller, CKMR Corporation. The page is undated |
| 159 W 23rd St listing [14] | The page loaded (HTTP 200), but the listing data comes from a third-party embed that wasn't fetched. **Unverified** |

**Verdict.** Bob's record includes standalone retail-condo sales, starting at $2.8M [12]. BKREA's pages also link to development-site sales from $600,000 to $2,025,000 [12, sidebar titles], so small deals are not off its menu. However, the condo deals on show predate 2011, so **BKREA's current minimum size for a retail-condo mandate is unknown; ask.** For our list it matters less than it seems: per PLUTO, **none of the 13 radar lots is a condo lot**. Their classes are J8, K1, K2, K4, H2, H3, C7, D4 and D6 [25], so every lead is a whole-building owner (50 Lexington is a co-op corporation).

**Why losing the ground-floor tenant can force a sale of the whole building**
- **Double hit.** Residential is typically 60 to 80% of a mixed-use building's value. A vacant ground floor still cuts NOI and widens the cap rate: in the worked example, 5.0% becomes 6.0 to 6.5%, a 25 to 35% value reduction [20]. Mixed-use buildings already trade 25 to 75 bps wider than pure residential [20].
- **The upstairs can't make up the loss.** Post-HSTPA, "stabilized units are permanently regulated with limited ways to raise rents." Mixed-use buildings with 6 or more units built before 1974 are generally stabilized [19, §6] (a secondary source). Bob puts rent-regulated values about 80% below peak [16]. Insurance for stabilized buildings rose from about $600 to $1,800 per unit between 2018 and 2025 [18].
- **Cost to re-let.** NYC retail TI typically runs $30 to $100 PSF [19, §5]. The 3.9% commercial rent tax applies south of 96th St [19, §6].
- **Re-letting speed depends on the corridor.** Asking rents rose in 8 of 16 Manhattan corridors in H1 2026, and SoHo and Madison Ave have fewer than 20 marketed spaces. Times Square and Herald Square still hold more than a third of available storefronts citywide [21]. That bears on radar #1 and #2 near Times Square [25].
- **Exit paths.** User buyers paid on average 16% more than investors across 1,023 Manhattan transactions under 100,000 SF, and a vacant building is the best fit for a user sale [17]. Private buyers dominate mixed-use from $2M to $15M; institutional buyers come in above $20M [20].
- **Refinancing.** No fetched source gives lender sizing rules. The link from lower NOI to a smaller supportable loan is our own reasoning, **not sourced**.

---

## Section 4: Confidence Boundaries and Pre-Call Objection Handling

| What we know from primary sources | What stays unknown until the broker calls the owner |
|---|---|
| Starbucks' U.S. mix is 9,974 company-operated and 6,804 licensed stores; licensees carry the operating costs [1] | Who signed each radar lease: the parent, a subsidiary LLC or a licensee, and whether a guarantee exists |
| Leases mix fixed base rent with a sales overage; Starbucks has extend-or-terminate options at its sole discretion; CVS renewals are not reasonably certain [1][2] | The rent, escalations, remaining term, and any kick-out, co-tenancy or go-dark clause in each radar lease |
| 516 Starbucks restructuring closures in FY2026 and 221 CVS closures in 2025, with lease exit costs booked [1][2] | Whether the Tier A closed stores are still paying, bought out or terminated (ACRIS shows no termination) |
| CVS stores move to "CVS Pharmacy" in the planned split, expected 1H 2028 [3] | Which CVS entity backs each lease after the split |
| A memorandum states its term and renewal limits, never rent [10]; none of our 13 lots has a recorded lease naming Starbucks or CVS [22][23] | The owner's loan maturity and terms (ACRIS records that a mortgage exists, not its terms) |
| Bob has sold retail condos for $2.8M and $34M [12][13]; BKREA sold 500 Columbus for $28M [15] | BKREA's current minimum deal size and appetite for retail-condo mandates; the regulatory status of each building's apartments (not pulled) |

**If Bob pushes back**
1. *"A credit tenant pays whether the store is open or not, so there's no distress."* "Agreed on the rent, which is why we watch the exits and the lease end. Starbucks' own 10-K says its leases often carry terminate options at its sole discretion, CVS says renewals aren't reasonably certain, and both closed hundreds of stores this year [1][2]."
2. *"You can't see the lease, so the radar is guessing."* "Right. ACRIS shows parties and dates, never rent, and on our 13 lots no lease memo even names the chain. The radar ranks who to call from public facts, and your relationships supply the lease."
3. *"Chains take a ground floor; we sell buildings."* "Every lead is a whole tax lot, not a condo unit. A ground-floor loss is a whole-building problem: your colleague Jake Hulsh's own example puts it at a 25 to 35% value hit [20]."

---

## Section 5: Bibliography and Fetch Audit Log

**Bibliography** (all sources accessed 2026-12-14)

1. Starbucks FY2026 Form 10-K: https://www.sec.gov/Archives/edgar/data/829224/000082922426000162/sbux-20260927.htm (Item 1 pp.7 to 9; Note 1 "Leases" p.56; Note 10 pp.75 and 76; Note 18 p.86)
2. CVS Health FY2025 Form 10-K: https://www.sec.gov/Archives/edgar/data/64803/000006480326000010/cvs-20251231.htm (Item 1 retail business; Item 2 Properties; Note 1 lease policy; Note 7 Leases; restructuring note)
3. CVS Health Q3 2026 Form 10-Q: https://www.sec.gov/Archives/edgar/data/64803/000006480326000108/cvs-20260930.htm (Note 1; balance sheet; Note 8 Lease Guarantees; Note 10 Subsequent Event)
4. InvestmentGrade.com, Starbucks Credit Rating and NNN Cap Rate (updated Oct 8, 2026; listings as of Dec 11, 2026): https://investmentgrade.com/starbucks-credit-rating-nnn-cap-rate/
5. Fisch and Berg, "Sale-Leaseback Transactions," NYLJ, Feb 18, 2015 (Paul, Weiss reprint, 3 pp.): https://www.paulweiss.com/media/5e1b5eg4/23feb15_nylj.pdf
6. 1031tax.com, NNN Lease Red Flags: https://1031tax.com/blog/nnn-lease-red-flags/ (not retrieved)
7. 1031tax.com, Evaluating an NNN Lease: https://1031tax.com/blog/evaluate-nnn-lease/ (not retrieved)
8. NY RPL §291-c: https://www.nysenate.gov/legislation/laws/RPP/291-C (not retrieved)
9. NY RPL §291-cc: https://www.nysenate.gov/legislation/laws/RPP/291-CC (not retrieved)
10. NYC DOF Checklist for Document Recording, LR-0729 Rev. 07.29.13, §I: https://www.nyc.gov/assets/finance/downloads/pdf/land_records/doc_recording_checklist.pdf
11. ACRIS Real Property Master: https://data.cityofnewyork.us/City-Government/ACRIS-Real-Property-Master/bnx9-e6tj, with the API at https://data.cityofnewyork.us/resource/bnx9-e6tj.json (schema read from `$limit=1`; metadata from /api/views/bnx9-e6tj.json)
12. BKREA, 1176 Second Ave retail condo: https://www.bkrea.com/insights/multi-level-retail-condo-at-1176-second-avenue-sells-in-upper-east-side-for-2-800-000
13. BKREA, Bleecker St portfolio: https://www.bkrea.com/insights/luxury-retail-portfolio-sale-in-west-village-manhattan-at-367-369-382-384-387-bleecker-street-for-34-000-000
14. BKREA, 159 W 23rd St listing: https://www.bkrea.com/listings?propertyId=159-west-23rd-street-new-york-sale
15. BKREA, 500 Columbus Ave sale: https://www.bkrea.com/press/mixed-use-upper-west-side-building-sells-to-terra-developers-for-28m
16. BKREA, Knakal on capital flow vs. transactions: https://www.bkrea.com/press/bob-knakal-examines-the-disconnect-between-capital-flow-and-transaction-activity-in-manhattan-investment-sales-market
17. BKREA, User Building Sale vs. Standard Investment Sale: https://www.bkrea.com/the-bkrea-market-intelligence/user-building-sale-vs-standard-investment-sale
18. BKREA Development Newsletter, Sept 2026 (§4, operating cost relief): https://www.bkrea.com/development-newsletter/september-2026
19. Skyline Properties, Mixed-Use Investment Guide (updated May 2026; §5 Ground Floor Retail, §6 Zoning and Regulatory): https://sky-nyc.com/guides/mixed-use-investment-guide
20. NYC Property Value, Mixed-Use Properties in NYC (by Jake Hulsh, BKREA; updated Nov 22, 2026): https://nycpropertyvalue.org/articles/mixed-use-properties-nyc
21. REBNY, H1 2026 Manhattan Retail Report press release (Jun 24 to 25, 2026): https://www.rebny.com/press-release/new-rebny-report-finds-manhattan-retail-momentum-extending-beyond-prime-corridors-in-first-half-of-2026/
22. ACRIS Real Property Legals API (BBL to document): https://data.cityofnewyork.us/resource/8h5j-fqxa.json
23. ACRIS Real Property Parties API: https://data.cityofnewyork.us/resource/636b-3b5g.json
24. ACRIS Document Control Codes API: https://data.cityofnewyork.us/resource/7isb-wh4c.json
25. Radar outputs on this branch: `top_10_landlords.csv` and `tier_a_closed_landlords.csv` (BBLs and PLUTO building classes)

**Fetch Audit Log** (UTC; SEC requests sent with `User-Agent: BKREAResearchScript jake.lehner@example.com`)

| # | First attempt (13:40Z) | Final status | Key section extracted / note |
|---|---|---|---|
| 1 | Proxy 403 (www.sec.gov not allowlisted) | **200** at 15:19Z, after Jake approved adding the www hosts | Store tables, Leases policy, Notes 10 and 18 |
| 2 | Proxy 403 | **200** at 15:19Z | Item 1, Item 2, Notes 1 and 7, restructuring |
| 3 | Proxy 403 | **200** at 15:19Z | Notes 1, 8 and 10; balance sheet |
| 4 | **200** | 200 | Rating, cap-rate table, landlord commentary |
| 5 | Proxy 403 | **200** at 15:19Z (PDF, 3 pp.) | Go-dark, sublease and §365 passages, p.2. The topic is sale-leasebacks |
| 6, 7 | curl error 92 (HTTP/2 PROTOCOL_ERROR); HTTP/1.1 retry got error 52 (empty reply from the site) | **Not retrieved** | No claims use these. A headless-browser retry was refused by session policy |
| 8, 9 | Proxy 403 | **HTTP 403 from the site** (Cloudflare "Just a moment" challenge), on both www and apex | **Statute text unverified** |
| 10 | Proxy 403 | **200** at 15:19Z (PDF) | §I, Memorandum of Lease |
| 11 | **200** (the page renders in JavaScript, so text came from the API) | API 200 | Schema, metadata, good-through date |
| 12 to 18 | Proxy 403 on www.bkrea.com | **200** on the same paths at bkrea.com (the apex, already allowlisted) | Deal facts. #14's listing data sits in a third-party embed: **unverified** |
| 19, 20 | **200** | 200 | §5 and §6; valuation article |
| 21 | Proxy 403 | **200** at 15:19Z | Key findings |
| 22 to 24 | 79 logged API calls: 61 returned 200, 17 returned 400 and 1 connection reset; plus 10 direct calls, all 200 | All needed data at 200 | The 400s came from a pattern-encoding bug in my first party-name pass; I reran that pass correctly and the results above come from the rerun. One connection reset was retried successfully |
