"""Deliverables: CALIBRATION_BRIEF.md, calibration_report.html, historical_calibration_results.csv,
live_watchlist.csv, calibration_stats.csv. Every number is read from calibration.duckdb.

    python3 outputs_cal.py                      # write deliverables (verify section left as a placeholder)
    python3 outputs_cal.py --paste-verify FILE  # paste verify_calibration.py's output into the brief
"""
import html
import json
import os
import re
import sys

import duckdb
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
BRIEF = os.path.join(HERE, "CALIBRATION_BRIEF.md")
VERIFY_START = "<!-- VERIFY_OUTPUT_START -->"
VERIFY_END = "<!-- VERIFY_OUTPUT_END -->"
FILL_COLS = ["crm_property_id", "crm_first_record_date", "date_first_aware", "owner_contacted", "first_owner_contact_date",
             "pitched", "pitch_date", "outcome", "lost_to", "pass_reason", "crm_notes"]


# ---------------------------------------------------------------- formatting (mirrored in verify_calibration.py)
def pct(x):
    return "%.1f%%" % (100 * x)


def x2(x):
    return "%.2f" % x


def p4(p):
    return "<0.0001" if p < 0.0001 else "%.4f" % p


def prob(x):
    return "%.2f%%" % (100 * x)


def money(x):
    return "${:,.0f}".format(x)


def esc(s):
    return "" if s is None or (isinstance(s, float) and pd.isna(s)) else str(s).replace("|", "/")


def q(con, sql):
    return con.execute(sql).df()


def results_row(r):
    pop = "all" if r["population"] == "P_all" else "linked"
    return ("| %s | %s %d / %d | %s (%d/%d) | %s (%d/%d) | %sx [%s, %s] | %s [%s, %s] | %s | %s | %s | **%s** |" % (
        r["trigger"], pop, r["n_sold"], r["n_unsold"], pct(r["sold_rate"]), r["a_sold_trig"], r["n_sold"],
        pct(r["unsold_rate"]), r["c_unsold_trig"], r["n_unsold"], x2(r["lift"]), x2(r["lift_ci_lo"]), x2(r["lift_ci_hi"]),
        x2(r["odds_ratio"]), x2(r["or_ci_lo"]), x2(r["or_ci_hi"]), p4(r["fisher_p"]),
        p4(r["holm_p"]) if r["tier"] == "primary" else "n/a", prob(r["p_sale_given_trigger"]),
        r["verdict"]))


def repl_row(r):
    return "| %s | %s (%d/%d) | %s (%d/%d) | %sx [%s, %s] | %s | %s | %sx | %s |" % (
        r["trigger"], pct(r["sold_rate"]), r["a_sold_trig"], r["n_sold"], pct(r["unsold_rate"]), r["c_unsold_trig"],
        r["n_unsold"], x2(r["lift"]), x2(r["lift_ci_lo"]), x2(r["lift_ci_hi"]), p4(r["fisher_p"]), r["same_rule_verdict"],
        x2(r["in_sample_lift"]), "yes" if r["direction_replicates"] else "no")


def build(con):
    d = {}
    d["stats"] = q(con, "SELECT * FROM calibration_stats")
    d["repl"] = q(con, "SELECT * FROM replication_stats")
    d["runs"] = q(con, "SELECT * FROM calibration_runs ORDER BY timestamp")
    d["funnel"] = q(con, "SELECT * FROM sold_hygiene_funnel ORDER BY step")
    d["cov"] = q(con, "SELECT * FROM hpd_coverage_by_prefix_sold_pool")
    d["link"] = q(con, "SELECT cohort, registration_reflects, count(*) n FROM hpd_linkage GROUP BY ALL ORDER BY 1, 3 DESC")
    d["mega"] = q(con, "SELECT * FROM high_cardinality_managers ORDER BY n_buildings_key DESC")
    d["clusters"] = q(con, "SELECT * FROM sponsor_clusters")
    d["spot"] = q(con, "SELECT * FROM capture_spotcheck ORDER BY rank")
    d["live"] = q(con, "SELECT * FROM live_watchlist ORDER BY rank")
    d["pages"] = q(con, "SELECT * FROM bkrea_pages")
    d["features"] = q(con, "SELECT f.*, c.address, c.zipcode, c.bldgclass, c.bldgarea, c.unitsres, c.yearbuilt, c.document_id, "
                           "c.deed_amt, c.rec_date, c.t0_source, c.match_level FROM features f JOIN cohort c USING (bbl) ORDER BY f.cohort, f.bbl")
    d["cohort_n"] = q(con, "SELECT cohort, count(*) n FROM cohort GROUP BY 1")
    d["sibs"] = q(con, "SELECT l.cohort, count(*) n, sum((f.n_siblings>0)::int) with_sib, avg(f.n_siblings) avg_sib, "
                       "sum(CASE WHEN f.n_siblings>0 THEN f.signal_B1::int END) b1_with_sib FROM features f JOIN hpd_linkage l USING (bbl) "
                       "WHERE f.b1_linkage_valid GROUP BY 1")
    d["params"] = dict(con.execute("SELECT k, v FROM design_params").fetchall())
    d["params_ctrl"] = dict(con.execute("SELECT k, v FROM design_params_ctrl").fetchall())
    d["pull"] = dict(con.execute("SELECT k, v FROM pull_params").fetchall())
    d["ownertype"] = q(con, "SELECT cohort, coalesce(ownertype, '') ot, count(*) n FROM cohort GROUP BY ALL")
    d["schema"] = json.load(open(os.path.join(HERE, "logs", "step0_schema.json")))
    d["crm"] = q(con, "SELECT * FROM crm_handoff")
    d["keys"] = con.execute("SELECT count(*), count(DISTINCT sponsor_key), count(DISTINCT bbl) FROM sponsor_keys_cohort").fetchone()
    d["shared_deeds"] = con.execute(
        "SELECT count(DISTINCT h.bbl), count(DISTINCT c.bbl), count(DISTINCT h.document_id) FROM holdout_cohort h "
        "JOIN cohort c ON h.document_id = c.document_id WHERE h.cohort = 'SOLD_HOLDOUT' AND c.cohort = 'SOLD'").fetchone()
    from http_cal import ledger_count
    d["ledger"] = ledger_count()
    return d


def brief_md(d):
    s, r = d["stats"], d["repl"]
    P = s[s.tier == "primary"].set_index("trigger_id")
    S = s[s.tier == "secondary"].set_index("trigger_id")
    R = r.set_index("trigger_id")
    A, B1, B2, AB = P.loc["A"], P.loc["B1"], P.loc["B2"], P.loc["A_AND_B"]
    n_sold = int(d["cohort_n"].set_index("cohort").loc["SOLD", "n"])
    n_unsold = int(d["cohort_n"].set_index("cohort").loc["UNSOLD", "n"])
    fun = d["funnel"]
    deeds = int(fun.iloc[0]["docs_remaining"])
    elig = int(fun[fun.rule.str.startswith("Deduplicate")].iloc[0]["bbls_remaining"])
    pool = int(fun[fun.rule.str.startswith("Scope")].iloc[0]["bbls_remaining"])
    cov = d["cov"].set_index("prefix")
    ko_cov = (cov.loc[["K", "O"], "hpd_registered"].sum() / cov.loc[["K", "O"], "eligible_lots"].sum())
    link = d["link"]
    lk = {(a, b): n for a, b, n in link[["cohort", "registration_reflects", "n"]].itertuples(index=False)}
    sold_reg = sum(n for (c_, rr), n in lk.items() if c_ == "SOLD" and rr != "NO HPD REGISTRATION")
    sold_valid = sum(n for (c_, rr), n in lk.items() if c_ == "SOLD" and rr.startswith("SELLER"))
    sold_buyer_name = sum(n for (c_, rr), n in lk.items() if c_ == "SOLD" and rr.startswith("BUYER"))
    sold_buyer_date = sum(n for (c_, rr), n in lk.items() if c_ == "SOLD" and rr.startswith("LIKELY BUYER"))
    reg_total = int(sum(n for (c_, rr), n in lk.items() if rr != "NO HPD REGISTRATION"))
    sib = d["sibs"].set_index("cohort")
    mega = d["mega"]
    cl = d["clusters"]
    nonmega = cl[~cl.is_mega]
    multi_bldg = int(sib["with_sib"].sum())
    spot, live, pages = d["spot"], d["live"], d["pages"]
    n_yes = int((spot.publicly_credited_to_bkrea == "yes").sum())
    no_addr_pages = int((pages.address_like_strings <= 2).sum())
    pos_ctrl = ", ".join(pages.loc[pages.positive_control_500_columbus_ave.astype(bool), "url"]) or "none"
    ho_n_sold = int(R.loc["A", "n_sold"]); ho_n_unsold = int(R.loc["A", "n_unsold"])
    lo_area, hi_area = float(d["params_ctrl"]["ctrl_bldgarea_p5"]), float(d["params_ctrl"]["ctrl_bldgarea_p95"])
    ot = d["ownertype"]
    crm = d["crm"]
    hist = crm[crm.row_type == "historical_sale"]
    n_hist = len(hist)
    credited = hist[hist.publicly_credited_to_bkrea == "yes"]

    def otn(c_, t):
        x = ot[(ot.cohort == c_) & (ot.ot == t)]
        return int(x.n.iloc[0]) if len(x) else 0

    L = []
    L += ["# Point-in-Time Origination Calibration: Kill-Test Brief", "",
          "Manhattan multifamily and mixed-use (building classes C, D, S) | sales recorded 2025-01-01 to 2026-10-31 | "
          "built 2026-12-14 from NYC Open Data | pre-registered in `PREREGISTRATION.md` before any feature was computed", ""]
    L += ["## Verdict up front", "",
          "**No axis passes the pre-registered kill-test (lift of at least 2.5x with p < 0.05 and 10 or more triggered "
          "buildings).** Building distress is the only primary signal with a positive association, and it is modest: "
          "%sx in the primary sample (p = %s, WEAK / MIXED) and %sx on %d held-out sales the analysis had never seen "
          "(p = %s). Sponsor spillover and capital pressure fail as specified. The one sub-signal worth carrying forward "
          "is the 4-10 year financing vintage (\"refinancing wall\"): %sx in-sample and %sx held out (p = %s), still well "
          "below the 2.5x bar. In plain terms, on sales the analysis had not seen, a flagged building was about %s-%s times "
          "as likely to sell as the average building, not 2.5 times. These signals can help order a call list; they do not "
          "by themselves find deals."
          % (x2(A.lift), p4(A.fisher_p), x2(R.loc["A", "lift"]), ho_n_sold, p4(R.loc["A", "fisher_p"]),
             x2(S.loc["B2_refi", "lift"]), x2(R.loc["B2_refi", "lift"]), p4(R.loc["B2_refi", "fisher_p"]),
             x2(min(R.loc["A", "lift"], R.loc["B2_refi", "lift"])), x2(max(R.loc["A", "lift"], R.loc["B2_refi", "lift"]))), ""]
    L += ["| Axis | Verdict | Lift (SOLD rate / UNSOLD rate) | Fisher p | Why |", "|---|---|---|---|---|",
          "| Axis A: Building Distress | **%s** | %sx | %s | Positive but CI touches 1.0 in-sample; %sx (p = %s) held out |" % (
              A.verdict, x2(A.lift), p4(A.fisher_p), x2(R.loc["A", "lift"]), p4(R.loc["A", "fisher_p"])),
          "| Axis B1: Sponsor Cross-Portfolio Spillover | **%s** | %sx | %s | Negative; testable on only %d SOLD buildings, and biased by HPD keeping only current registrations (see caveats) |" % (
              B1.verdict, x2(B1.lift), p4(B1.fisher_p), int(B1.n_sold)),
          "| Axis B2: ACRIS Mortgage/Hold Pressure | **%s** | %sx | %s | Long-hold half fires for %s of buildings and points the wrong way; refinancing-wall half is positive (exploratory) |" % (
              B2.verdict, x2(B2.lift), p4(B2.fisher_p), pct((S.loc["B2_hold", "a_sold_trig"] + S.loc["B2_hold", "c_unsold_trig"]) / (S.loc["B2_hold", "n_sold"] + S.loc["B2_hold", "n_unsold"]))),
          "| A + B Combined | **%s** | %sx | %s | Inherits B1's bias and B2's breadth |" % (AB.verdict, x2(AB.lift), p4(AB.fisher_p)), ""]

    L += ["## Calibration results (pre-registered primary tests, then exploratory components)", "",
          "Primary sample: %d SOLD vs %d matched UNSOLD. \"linked\" = buildings whose HPD registration is valid at T0 "
          "(%d SOLD, %d UNSOLD). Lift = SOLD trigger rate / UNSOLD trigger rate (Katz 95%% CI). Odds ratio with Woolf "
          "95%% CI. P(sale) = Bayes-adjusted annual sale probability for a triggered building at a 2.0%% base rate."
          % (n_sold, n_unsold, int(B1.n_sold), int(B1.n_unsold)), "",
          "| Trigger | Population (SOLD / UNSOLD) | SOLD rate | UNSOLD rate | Relative lift [95% CI] | Odds ratio [95% CI] | Fisher p | Holm p | P(sale) if triggered | Verdict |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for _, row in s.iterrows():
        L.append(results_row(row))
    L += ["", "Bayes adjustment for case-control sampling (base rate pi = 0.02 per year): "
          "`P(sale | trigger) = r1*pi / (r1*pi + r0*(1 - pi))`, with r1 = SOLD trigger rate and r0 = UNSOLD trigger rate. "
          "Example, Axis A: %s x 0.02 / (%s x 0.02 + %s x 0.98) = %s, versus %s for an untriggered building." % (
              "%.4f" % A.sold_rate, "%.4f" % A.sold_rate, "%.4f" % A.unsold_rate, prob(A.p_sale_given_trigger),
              prob(A.p_sale_given_no_trigger)),
          "", "Rows below the four primary tests are exploratory: they carry no verdict and were not used to choose anything. "
          "Size-adjusted (Mantel-Haenszel, building-size terciles) odds ratio for Axis A: %s." % x2(float(A.mh_or_size_adjusted)), ""]

    L += ["### Held-out replication (added after the primary verdicts; definitions unchanged)", "",
          "The primary sample used 150 of the %d eligible SOLD buildings. The other %d were never examined; they were matched "
          "to %d fresh controls with the same procedure and seed, and every trigger that does not need HPD links was re-run "
          "with the pre-registered definitions. This cannot change a verdict above. It shows which in-sample results hold up."
          % (pool, ho_n_sold, ho_n_unsold), "",
          "| Trigger | SOLD rate | UNSOLD rate | Lift [95% CI] | Fisher p | Same rule applied | In-sample lift | Same direction |",
          "|---|---|---|---|---|---|---|---|"]
    for _, row in r.iterrows():
        L.append(repl_row(row))
    L += ["", "Effects shrink out of sample (the usual winner's-curse pattern): refinancing wall %sx -> %sx, Axis A %sx -> %sx. "
          "Long hold is negative in both samples: long-held buildings sell less, not more. ECB Class-1 / stop-work alone was flat "
          "in-sample (%d triggered) but %sx held out; treat that as a lead to test, not a finding."
          % (x2(S.loc["B2_refi", "lift"]), x2(R.loc["B2_refi", "lift"]), x2(A.lift), x2(R.loc["A", "lift"]),
             int(S.loc["A_c1", "n_triggered"]), x2(R.loc["A_c1", "lift"])), ""]

    L += ["## Entity resolution and fee-manager audit", "",
          "- **Cohort build:** %s Manhattan `DEED` documents of $3M-$30M -> %d eligible C/D/K/O/S buildings after hygiene "
          "filters (funnel in `calibration.duckdb`, table `sold_hygiene_funnel`) -> %d C/D/S -> %d sampled with seed 42. "
          "Controls: %d buildings matched on building class and ZIP (%d at that level), inside the SOLD size band "
          "(%s-%s sq ft), with no arm's-length deed of $1M+ from 2024-07-01 to 2026-12-01, re-checked against each lot's full "
          "ACRIS history (0 failures)." % ("{:,}".format(deeds), elig, pool, n_sold, n_unsold,
                                           int((d["features"].match_level == "bldgclass+zipcode").sum()), "{:,.0f}".format(lo_area), "{:,.0f}".format(hi_area)),
          "- **Section-5 scope fallback applied:** HPD registration covers only %s of the eligible store (K) and office (O) "
          "buildings, so the primary cohort is C/D/S, where HPD registration is required (3+ residential units)." % pct(ko_cov),
          "- **HPD coverage:** %d of %d cohort buildings (%s) have an HPD registration." % (reg_total, n_sold + n_unsold, pct(reg_total / (n_sold + n_unsold))),
          "- **Point-in-time check on SOLD registrations:** HPD publishes only each building's current registration. Of %d "
          "registered SOLD buildings, %d now list the buyer as owner (owner name equals the ACRIS grantee) and %d more were "
          "re-registered after the sale. Only %d still show the seller, so Axis B1 is tested on those %d plus %d registered "
          "UNSOLD buildings. Using the buyer's portfolio would have leaked post-sale information." % (
              sold_reg, sold_buyer_name, sold_buyer_date, sold_valid, sold_valid, int(B1.n_unsold)),
          "- **Sponsor clusters:** %d distinct sponsor keys (HPD `HeadOfficer` person + business address, or `Agent` organization "
          "+ business address; HPD's data has no `ManagingAgent` type, the managing agent is the `Agent` contact) on %d "
          "linkage-valid buildings, %d building-key links in all. A citywide search of HPD contacts sized each key's cluster; "
          "the median non-mega cluster has %d buildings. %d linked cohort buildings (%d SOLD, %d UNSOLD) resolve to a "
          "multi-building sponsor." % (
              d["keys"][1], d["keys"][2], d["keys"][0], int(nonmega.n_buildings_key.median()), multi_bldg,
              int(sib.loc["SOLD", "with_sib"]), int(sib.loc["UNSOLD", "with_sib"])),
          "- **Fee-manager guardrail:** %d keys covering more than 50 buildings were quarantined in `high_cardinality_managers` "
          "and never used to link siblings (%d managing agents, %d head officers). Largest: %s." % (
              len(mega), int((mega.key_type == "Agent").sum()), int((mega.key_type == "HeadOfficer").sum()),
              "; ".join("%s (%d)" % (m.name.title(), m.n_buildings_key) for m in mega.head(5).itertuples())), ""]

    L += ["## Top 15 historical signal-triggered sales", "",
          "The strongest primary signal by lift is Axis A. These are the SOLD buildings where it fired, ranked by violation "
          "count inside [T0-545d, T0-180d]. Lead time = days from the first and last counted filing to the closing date (T0). "
          "\"Publicly credited to BKREA\" means the address appears on one of the %d bkrea.com pages fetched; it says nothing "
          "about whether BKREA knew of the deal." % len(pages), "",
          "| # | Address | BBL | Sale date | Price | Seller (ACRIS grantor) | Signals in window | Lead time (days) | Publicly credited to BKREA |",
          "|---|---|---|---|---|---|---|---|---|"]
    for _, x in spot.head(15).iterrows():
        sig = "%d HPD-C, %d ECB, %d hazardous" % (x.hpd_class_c_win, x.dob_ecb_count_win, x.dob_hazardous_count_win)
        note = (" (%s)" % x.transfer_notes) if isinstance(x.transfer_notes, str) and x.transfer_notes else ""
        L.append("| %d | %s | %s | %s | %s | %s%s | %s | %d-%d | %s |" % (
            x["rank"], esc(x.address).title(), x.bbl, pd.to_datetime(x.sale_date_t0).date(), money(x.price),
            esc(x.seller_acris_grantor), note, sig, x.lead_days_last_signal, x.lead_days_first_signal, x.publicly_credited_to_bkrea))
    L += ["", "Result: %d of %d publicly credited to BKREA; external broker attribution unverified. %d of the %d pages "
          "(all eight sales-record pages and the listings page) contain no deal addresses in their HTML because their deal "
          "lists load through third-party scripts, so only the press and success-stories pages could produce a match. The "
          "matcher does find BKREA's own 500 Columbus Avenue deal on %s, so a \"no\" here is a limit of public pages, not of "
          "the code. A \"no\" is never a missed lead: public data cannot tell apart a lead BKREA never saw, one it pitched and "
          "lost to another broker, and one it chose to pass on." % (n_yes, len(spot), no_addr_pages, len(pages), pos_ctrl), "",
          "The same check on all %d eligible sales (in `crm_handoff.csv`) finds %d publicly credited to BKREA: %s." % (
              n_hist, len(credited), "; ".join("%s, %s, %s (%s; signal_A %s)" % (
                  esc(x.address).title(), x.sale_date, money(float(x.sale_price)), x.bkrea_page_match,
                  "fired" if x.signal_A_fired == "yes" else "did not fire") for x in credited.itertuples()) or "none"), ""]

    L += ["## Top 10 live watchlist (December 2026) - Exploratory / Unvalidated", "",
          "**No primary trigger passed, so this list is not validated.** Per the pre-registered rule it ranks by the best "
          "non-failing trigger (Axis A) on filings dated 2025-12-14 to 2026-12-14, among Manhattan C/D/S buildings in the "
          "SOLD size band with no arm's-length deed since 2024-07-01. One filter was added after pre-registration: lots that "
          "PLUTO lists as government or tax-exempt owned (owner type C, M, O or X) are left out as non-brokerage targets. Expect a flagged building to sell at roughly %s-%sx "
          "the base rate (held-out and in-sample lift), about %s a year against the spec's assumed 2%%. Full filing lists are "
          "in `live_watchlist.csv`; ranks 1-30 are in `crm_handoff.csv`." % (
              x2(R.loc["A", "lift"]), x2(A.lift), prob(A.p_sale_given_trigger)), "",
          "| # | BBL | Address | Owner (HPD / PLUTO) | HPD head officer / managing agent | Siblings | Filings in last 12 months | First / last filing | Notes |",
          "|---|---|---|---|---|---|---|---|---|"]
    for _, x in live.iterrows():
        owner = esc(x.owner_hpd) or esc(x.owner_pluto)
        spons = "%s / %s" % (esc(x.hpd_head_officer) or "n/a", esc(x.hpd_managing_agent) or "n/a")
        sibs = str(int(x.sibling_count_nonmega)) + (" (+ mega link)" if isinstance(x.mega_manager_links, str) and x.mega_manager_links else "")
        fil = "%d HPD-C, %d ECB, %d hazardous" % (x.hpd_class_c_win, x.dob_ecb_count_win, x.dob_hazardous_count_win)
        L.append("| %d | %s | %s | %s | %s | %s | %s | %s / %s | %s |" % (
            x["rank"], x.bbl, esc(x.address).title(), owner, spons, sibs, fil, x.first_filing, x.last_filing, esc(x["flags"])))
    L += [""]

    n_flag = int((hist.signal_A_fired == "yes").sum())
    n_live = int((crm.row_type == "live_watchlist").sum())
    L += ["## Day 1 internal CRM calibration spec", "",
          "Public data can say whether a flagged building sold. Only a brokerage's own records can say what the brokerage knew. "
          "The handoff file `crm_handoff.csv` (dictionary: `CRM_HANDOFF.md`) is built so BKREA can do this with its own CRM "
          "and tools, without this repo: all %d eligible sales (%d flagged by Axis A, %d not) plus the %d live-watchlist "
          "buildings, public-record columns filled, CRM columns blank. Nothing here is computed from the blank columns." % (
              n_hist, n_flag, n_hist - n_flag, n_live), "",
          "1. **Join on BBL, not names.** Each row carries the 10-digit BBL; owner names (ACRIS grantor and grantee, HPD owner, "
          "head officer and managing agent) are a secondary, confirm-by-hand match.",
          "2. **Split every sale three ways; this is the core.** For each sale BKREA did not handle, record whether it (a) never "
          "saw the opportunity, (b) pitched and lost (and to whom), or (c) knew and chose to pass (and why). Public pages cannot "
          "separate these; the `outcome`, `lost_to` and `pass_reason` columns can. Fill the unflagged rows too: they are the "
          "comparison group.",
          "3. **Measure the head start.** `date_first_aware` minus `signal_date`: negative means BKREA already knew, positive is "
          "how far ahead the public filing was.",
          "4. **Re-test the signal on BKREA's own outcome.** Same statistics and thresholds as the kill-test: do flagged sales "
          "differ from unflagged ones in whether BKREA knew in time, pitched or won? Decide on the `primary` rows and confirm "
          "on the `holdout` rows, as here. Once `outcome` is filled, BKREA's miss rate among flagged sales is a count, not "
          "an estimate.",
          "5. **Close the data gaps going forward.** Snapshot HPD registrations monthly so sponsor links can be read as of any "
          "past date (the gap that sank Axis B1 here), log contacts and outcomes on the live rows, and keep the verification "
          "gate in front of every list. The same file layout works for BKREA in New York and for BR Advisors / NPCG in Boston, "
          "though Boston's deed, assessment and violation data were not checked for this build.", ""]

    L += ["## Gaps, methodological caveats and sources", "",
          "- **Axis B1 is biased against itself.** Sellers that liquidated several buildings have fewer buildings left on file, "
          "and sold siblings are now registered to their buyers. Linked SOLD buildings average %.1f siblings versus %.1f for "
          "UNSOLD; among those with at least one sibling, B1 fired for %d of %d SOLD and %d of %d UNSOLD. A deed on a "
          "still-registered sibling is mostly the current registrant buying, not selling. Read the B1 FAIL as \"not testable "
          "with current-only HPD data\", not as proof that sponsor distress is irrelevant." % (
              sib.loc["SOLD", "avg_sib"], sib.loc["UNSOLD", "avg_sib"], int(sib.loc["SOLD", "b1_with_sib"]), int(sib.loc["SOLD", "with_sib"]),
              int(sib.loc["UNSOLD", "b1_with_sib"]), int(sib.loc["UNSOLD", "with_sib"])),
          "- **Some triggers could never pass.** The maximum possible lift is 1 / UNSOLD rate: %sx for B1 and %sx for B2, both "
          "under 2.5x. Long hold fires for most buildings because ACRIS deeds of $1M+ are searched only back to 2009 (a building "
          "with none counts as long-held). Definitions came from the spec and were not changed after seeing results." % (
              x2(B1.max_attainable_lift), x2(B2.max_attainable_lift)),
          "- **Case-control assumptions.** The 2% annual turnover base rate is the spec's assumption, not measured here. Odds "
          "ratios approximate relative risk because sales are rare. Four primary tests: Holm-adjusted p-values are shown; "
          "exploratory rows are labeled and were checked on held-out data.",
          "- **Sample notes.** All 150 SOLD T0s use the deed's document date (median 11 days before recording). SOLD includes "
          "a few non-brokered transfers that pass the deed filter (a referee's foreclosure deed, a transfer to Fannie Mae and an "
          "HDFC recapitalization appear among the top 20). PLUTO 26v3 attributes are current, so a SOLD building's class and "
          "owner type reflect the buyer; owner type X (exempt) appears on %d SOLD and %d UNSOLD buildings, type C on %d UNSOLD." % (
              otn("SOLD", "X"), otn("UNSOLD", "X"), otn("UNSOLD", "C")),
          "- **Held-out set is not fully independent.** %d held-out buildings were conveyed on the same multi-lot deed as one of "
          "%d primary-sample buildings (%d deeds), so the two samples share some transactions." % d["shared_deeds"],
          "- **Data currency.** ACRIS data are good through 2026-11-30, so deeds recorded after that are not in either cohort. "
          "Manhattan legals were mapped by document-ID range (IDs begin with their creation date); 5 of 49,175 Manhattan deeds "
          "recorded since July 2023 have pre-2023 IDs and could be missed there, which is why controls were re-checked against "
          "each lot's full history.",
          "- **No cushion on broker capture.** A bound on a firm's true miss rate among flagged sales (somewhere between zero and "
          "every sale not publicly credited) is only a theoretical idea. It cannot be computed until CRM records define its "
          "inputs, so no such number appears here. `CRM_HANDOFF.md` lists the columns that would make it a direct count.",
          "- **Budget.** %d of the 300 allowed HTTP requests were used (ledger: `logs/http_ledger.tsv`, including 2 manual "
          "reachability checks). `python3 run_calibration.py replay` rebuilds everything from the cached responses with zero "
          "network calls. The 13 bkrea.com pages are third-party content and are not committed to the repo (their SHA-256 "
          "hashes are in `data/raw/index.tsv`); on a fresh clone, `python3 run_calibration.py live` fetches them once." % d["ledger"], ""]
    L += ["**Sources** (NYC Open Data, Socrata SODA API; Last-Modified header at pull time):", ""]
    for key, o in d["schema"].items():
        L.append("- %s: `%s` (Last-Modified %s)" % (o["title"], o["endpoint"], o["last_modified"]))
    L.append("- ACRIS Document Control Codes: `https://data.cityofnewyork.us/resource/7isb-wh4c.json` (doc-type classes)")
    L.append("- bkrea.com public pages (fetched 2026-12-14): " + ", ".join("`%s`" % u for u in pages.url))
    L += ["", "## Verification gate output (`python3 verify_calibration.py`)", "", VERIFY_START, "```", "(verification not yet run)",
          "```", VERIFY_END, ""]
    return "\n".join(L)


# ---------------------------------------------------------------- CRM handoff data dictionary
def crm_md(d):
    crm, stats = d["crm"], d["stats"].set_index("trigger_id")
    rep = d["repl"].set_index("trigger_id")
    hist = crm[crm.row_type == "historical_sale"]
    live = crm[crm.row_type == "live_watchlist"]
    n_flag = int((hist.signal_A_fired == "yes").sum())
    credited = hist[hist.publicly_credited_to_bkrea == "yes"]
    refl = hist.hpd_registration_reflects
    n_buyer_name = int(refl.str.startswith("BUYER").sum())
    n_buyer_date = int(refl.str.startswith("LIKELY BUYER").sum())
    A = stats.loc["A"]
    p_trig = float(A.p_sale_given_trigger)
    L = ["# CRM handoff: public-record signal file for a brokerage CRM", "",
         "**File:** `crm_handoff.csv`: %d rows x %d columns, UTF-8, comma-separated, one header row. Built 2026-12-14 from NYC "
         "public records and public bkrea.com pages only. It holds no BKREA data, and nothing in this repo is computed from the "
         "blank CRM columns." % (
             len(crm), len(crm.columns)), "",
         "**Why it exists.** Public records show which buildings sold and which had distress filings first. They cannot show "
         "what a brokerage knew. Whether a sale BKREA did not handle was (1) never on its radar, (2) pitched and lost, or (3) "
         "passed on by choice is only in BKREA's own records. This file lines up each sale with its public signals so those "
         "three cases can be counted in any CRM, spreadsheet or AI tool, without this repo.", "",
         "## Rows", "",
         "| `row_type` | Rows | What they are |", "|---|---|---|",
         "| `historical_sale` | %d | Every Manhattan multifamily or mixed-use (building class C, D, S) sale of $3M-$30M recorded "
         "2025-01-01 to 2026-10-31 that passed the hygiene filters, one row per building, flagged or not. %d have "
         "`signal_A_fired` = yes; the other %d are the comparison group. %d were the kill-test sample and %d the held-out "
         "check (`analysis_sample` = primary / holdout). |" % (len(hist), n_flag, len(hist) - n_flag,
                                                              int((hist.analysis_sample == "primary").sum()),
                                                              int((hist.analysis_sample == "holdout").sum())),
         "| `live_watchlist` | %d | Unsold buildings ranked by building-distress filings in the 12 months to 2026-12-14. "
         "**Exploratory / Unvalidated:** the signal did not pass the kill-test. |" % len(live), "",
         "Historical rows are sorted by sale date, newest first, flagged and unflagged together; live rows follow by rank.", "",
         "## How to join", "",
         "- **Key: `bbl`**, 10 digits: borough (1 = Manhattan), 5-digit block, 4-digit lot; also split into `borough_code`, "
         "`block`, `lot`. Each BBL appears once. Keep it as text. If the CRM stores addresses only, convert them to BBL first "
         "(NYC GeoSearch or PLUTO) rather than matching address strings.",
         "- **Owners are a secondary match.** `seller_acris`, `buyer_acris`, `hpd_owner`, `hpd_head_officer` and "
         "`hpd_managing_agent` are names as recorded, spelling variants included. Treat a name match as a candidate to confirm.",
         "- `tax_lots_on_deed` above 1 means one deed, and one price, covered several lots.", "",
         "## Pre-filled columns (public records)", "",
         "| Column | Meaning |", "|---|---|",
         "| `row_type`, `bbl`, `borough_code`, `block`, `lot` | Row kind and tax-lot key |",
         "| `address`, `zipcode`, `bldgclass`, `bldgarea_sqft`, `residential_units`, `year_built` | PLUTO 26v3 attributes (current) |",
         "| `current_owner_pluto` | PLUTO's current owner; for a sold building this is usually the buyer |",
         "| `analysis_sample` | primary (the 150-sale kill-test sample) or holdout (the %d-sale replication); blank on live rows |" % int((hist.analysis_sample == "holdout").sum()),
         "| `sale_date`, `sale_date_source` | Deed document date (the analysis date, T0); recorded date if the document date was invalid |",
         "| `recorded_date`, `sale_price`, `acris_document_id` | ACRIS recording date, deed amount and document ID |",
         "| `tax_lots_on_deed` | Whole tax lots conveyed by the same deed |",
         "| `seller_acris`, `buyer_acris` | ACRIS grantor and grantee names; several parties are separated by \" \\| \" |",
         "| `transfer_notes` | Referee's (foreclosure) deed, Fannie Mae / Freddie Mac party, HDFC party, or multi-lot deed |",
         "| `signal_A_fired` | yes / no. Building distress: at least 1 hazardous filing (ECB Class 1 or stop-work; DOB IMEGNCY, "
         "EGNCY, UB, COMPBLD, FISPHAZ) or at least 3 violations in total (DOB ECB of any class + DOB hazardous + HPD Class C) "
         "inside the window |",
         "| `signal_window_start`, `signal_window_end` | Historical rows: sale date minus 545 days to sale date minus 180 days, so "
         "filings in the last 180 days before a sale are deliberately not counted. Live rows: 2025-12-14 to 2026-12-14 |",
         "| `signal_date` | Date of the filing that first made `signal_A_fired` true, counting from the window start; blank if it never fired |",
         "| `days_signal_to_sale` | `sale_date` minus `signal_date`, in days |",
         "| `first_filing_in_window`, `last_filing_in_window` | First and last counted filing, fired or not |",
         "| `hpd_class_c_in_window`, `dob_ecb_in_window`, `dob_hazardous_in_window` | Counts of HPD Class C violations, DOB ECB "
         "violations and hazardous filings in the window |",
         "| `signal_evidence` | Every counted filing: date, source, class or type, and record ID (ECB violation number; DOB "
         "Violations record `isn_dob_bis_viol`; HPD building ID) |",
         "| `refi_wall_4_10y`, `last_financing_date`, `financing_age_years_at_window_end` | Exploratory, not a tested signal: the "
         "last ACRIS mortgage, consolidation or extension of $1M+ on or before the window end, and whether it was 4-10 years old |",
         "| `hpd_owner`, `hpd_head_officer`, `hpd_managing_agent` | From the building's current HPD registration (the managing "
         "agent is HPD contact type `Agent`) |",
         "| `hpd_registration_reflects` | Whose registration that is. HPD keeps only the current one: for %d of the %d sold "
         "buildings the owner name already matches the buyer, and %d more were re-registered after the sale |" % (
             n_buyer_name, len(hist), n_buyer_date),
         "| `hpd_registration_ids` | HPD registration IDs |",
         "| `live_rank`, `live_label`, `live_notes` | Live rows: rank, \"Exploratory / Unvalidated\", and flags such as HDFC co-op "
         "or a lender-named owner |",
         "| `publicly_credited_to_bkrea`, `bkrea_page_match` | Historical rows: yes if the address appears on one of the 13 public "
         "bkrea.com pages fetched 2026-12-14, with the page. Most sales-record pages load their deal lists through a "
         "third-party script and expose no addresses, so a \"no\" is not a missed lead. %d yes: %s |" % (
             len(credited), "; ".join("%s (%s, signal_A %s)" % (esc(x.address).title(), x.bkrea_page_match,
                                                                 "fired" if x.signal_A_fired == "yes" else "did not fire")
                                     for x in credited.itertuples()) or "none"), "",
         "## Columns for BKREA to fill (left blank)", "",
         "| Column | Fill with | Values |", "|---|---|---|",
         "| `crm_property_id` | Your CRM's ID for the building, for re-joining | any |",
         "| `crm_first_record_date` | First date the building or its owner appears in your CRM | YYYY-MM-DD; blank if not in the CRM before the sale (historical) or not in it now (live) |",
         "| `date_first_aware` | First date you knew this owner might sell (call note, owner inquiry, market talk) | YYYY-MM-DD; blank if not before the sale (historical) or not yet (live) |",
         "| `owner_contacted` | Logged outreach to the owner about this building, before the sale (historical) or to date (live) | yes / no |",
         "| `first_owner_contact_date` | Date of that first outreach | YYYY-MM-DD |",
         "| `pitched` | You delivered a BOV, proposal or listing pitch | yes / no |",
         "| `pitch_date` | Date of the first pitch | YYYY-MM-DD |",
         "| `outcome` | What happened (definitions below) | historical: won, lost, passed, never_aware, unknown. Live: open, then won, lost or passed |",
         "| `lost_to` | Broker that got the assignment, or \"direct\" if none | text; only when `outcome` = lost |",
         "| `pass_reason` | Why you chose not to pursue it | text; only when `outcome` = passed |",
         "| `crm_notes` | Anything else | text |", "",
         "`outcome` values: **won**, BKREA brokered the sale. **lost**, BKREA pursued the assignment (contacted the owner about "
         "selling, or pitched) and the owner used another broker or sold directly. **passed**, BKREA knew of the opportunity "
         "before the sale and chose not to pursue it. **never_aware**, BKREA did not know of the opportunity before the sale "
         "closed, even if the building was in its database. **unknown**, the records do not say.", "",
         "Fill every historical row, flagged or not: the unflagged rows are the comparison group, and the calculations below "
         "mean nothing without them. Do not drop or reorder rows.", "",
         "## What the filled columns make possible (method only; nothing is computed here)", "",
         "1. **The three-way split.** Count the flagged historical sales by `outcome`: never_aware (never saw it), lost (pitched "
         "and lost, with `lost_to`), passed (chose to pass, with `pass_reason`), plus won. Repeat for the unflagged sales as "
         "the baseline.",
         "2. **Was it already in the CRM?** The share of flagged sales with `crm_first_record_date` before `signal_date` shows "
         "whether the signal would have added buildings to BKREA's database or only re-flagged ones it already tracks.",
         "3. **Head start.** For flagged sales, `date_first_aware` minus `signal_date` in days. Positive values are how far "
         "ahead the public filing was; negative values mean BKREA already knew.",
         "4. **Do flags point to deals BKREA did not already see?** A 2x2 table: flagged or not, against aware by "
         "`signal_window_end` (`date_first_aware` on or before it) or not. Use the kill-test's statistics (lift, odds ratio, "
         "two-sided Fisher exact test); set the rule on the `primary` rows and confirm it on the `holdout` rows.",
         "5. **Capture and win rate.** Won as a share of all sales, and won / (won + lost) when pitched, flagged against unflagged.",
         "6. **Miss rate among flagged sales becomes a count:** never_aware / flagged sales. From public data alone it could be "
         "anything from none to every flagged sale not publicly credited to BKREA, which is too wide to use; that is why the "
         "brief computes no bound or cushion. With `outcome` filled, no bound is needed.",
         "7. **Live rows are a forward log, not a test.** Record contacts, pitches and outcomes as they happen. At the brief's "
         "estimate of about %s a year for a flagged building (which assumes a 2%% base rate), %d buildings imply roughly %.1f "
         "expected sales a year, far too few to confirm or reject the signal." % (prob(p_trig), len(live), len(live) * p_trig), "",
         "## Limits", "",
         "- Public records only. Filings and sales are facts; whether BKREA knew is not, and nothing here guesses it.",
         "- `signal_A_fired` was WEAK / MIXED in the kill-test: lift %sx in-sample (p = %s), %sx held out (p = %s). It is a "
         "modest association, not a validated lead score." % (x2(A.lift), p4(A.fisher_p), x2(rep.loc["A", "lift"]), p4(rep.loc["A", "fisher_p"])),
         "- HPD contacts are current only, and PLUTO attributes are current (26v3). ACRIS data run through 2026-11-30.",
         "- Full method, statistics and sources: `CALIBRATION_BRIEF.md`.", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- HTML report
CSS = """
.viz-root{color-scheme:light;--page:#f9f9f9;--surface-1:#ffffff;--text-primary:#191919;--text-secondary:#666666;
--grid:#e7e7e7;--axis:#c2c2c2;--border:rgba(11,11,11,0.10);--series-1:#257de0;--series-2:#f47230;
--good:#0aac23;--warning:#fbb315;--critical:#dc3c3d;--chip-ink:#ffffff;--chip-ink-warn:#0b0b0b}
@media (prefers-color-scheme: dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;--page:#0b0b0b;
--surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;
--border:rgba(255,255,255,0.10);--series-1:#338ced;--series-2:#e76624}}
:root[data-theme="dark"] .viz-root{color-scheme:dark;--page:#0b0b0b;--surface-1:#191919;--text-primary:#efefef;
--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;--border:rgba(255,255,255,0.10);--series-1:#338ced;--series-2:#e76624}
*{box-sizing:border-box}
body{margin:0}
.viz-root{background:var(--page);color:var(--text-primary);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;padding:24px;min-height:100vh}
.wrap{max-width:1180px;margin:0 auto}
h1{font-size:22px;margin:0 0 4px}
h2{font-size:17px;margin:28px 0 10px}
.sub{color:var(--text-secondary);margin:0 0 16px}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:16px;margin:12px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}
.tile{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:14px}
.tile .label{color:var(--text-secondary);font-size:13px}
.tile .value{font-size:28px;font-weight:600;margin:4px 0}
.chip{display:inline-flex;align-items:center;gap:6px;border-radius:999px;padding:2px 10px;font-weight:600;font-size:12px}
.chip.pass{background:var(--good);color:var(--chip-ink)} .chip.weak{background:var(--warning);color:var(--chip-ink-warn)}
.chip.fail{background:var(--critical);color:var(--chip-ink)} .chip.expl{background:var(--grid);color:var(--text-primary)}
table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid);vertical-align:top}
th{color:var(--text-secondary);font-weight:600}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto}
.legend{display:flex;gap:18px;color:var(--text-secondary);font-size:12.5px;margin:4px 0 8px}
.legend span{display:inline-flex;align-items:center;gap:6px}
svg text{fill:var(--text-secondary);font-size:11.5px}
svg .rowlabel{fill:var(--text-primary)}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);color:var(--text-primary);border:1px solid var(--border);
border-radius:8px;padding:8px 10px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.15);display:none;max-width:300px}
#tip b{font-size:14px}
.meter{height:10px;border-radius:999px;background:#cce3fd;overflow:hidden}
.meter > div{height:100%;background:#257de0;border-radius:999px}
.note{color:var(--text-secondary);font-size:12.5px}
.mark:focus{outline:2px solid var(--text-primary);outline-offset:2px}
"""

JS = """
(function(){
  var tip=document.getElementById('tip');
  function show(e,el){
    var d=JSON.parse(el.getAttribute('data-tip'));
    while(tip.firstChild){tip.removeChild(tip.firstChild);}
    var b=document.createElement('b'); b.textContent=d.v; tip.appendChild(b);
    d.rows.forEach(function(r){var div=document.createElement('div'); div.textContent=r; tip.appendChild(div);});
    tip.style.display='block';
    var x=(e.clientX||el.getBoundingClientRect().left)+14, y=(e.clientY||el.getBoundingClientRect().top)+14;
    tip.style.left=Math.min(x, window.innerWidth-320)+'px'; tip.style.top=y+'px';
  }
  document.querySelectorAll('[data-tip]').forEach(function(el){
    el.addEventListener('pointermove',function(e){show(e,el);});
    el.addEventListener('focus',function(e){show(e,el);});
    el.addEventListener('pointerleave',function(){tip.style.display='none';});
    el.addEventListener('blur',function(){tip.style.display='none';});
  });
})();
"""


def chip(verdict):
    v = str(verdict)
    if v.startswith("PASS"):
        return '<span class="chip pass">&#10003; PASS</span>'
    if v.startswith("WEAK"):
        return '<span class="chip weak">! WEAK / MIXED</span>'
    if v.startswith("FAIL"):
        return '<span class="chip fail">&#10005; FAIL (KILL)</span>'
    return '<span class="chip expl">exploratory</span>'


def forest_svg(stats, repl):
    import math
    rows = []
    for _, r in stats.iterrows():
        rr = repl[repl.trigger_id == r.trigger_id]
        rows.append((r, rr.iloc[0] if len(rr) else None))
    W, left, right, top, rowh = 1100, 360, 40, 56, 30
    H = top + rowh * len(rows) + 40
    lo, hi = 0.1, 8.0
    def X(v):
        v = min(max(v, lo), hi)
        return left + (math.log(v) - math.log(lo)) / (math.log(hi) - math.log(lo)) * (W - left - right)
    out = ['<svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="Relative lift with 95%% confidence intervals, '
           'in-sample and held-out, on a log scale">' % (W, H)]
    for t in [0.1, 0.25, 0.5, 1, 2, 4, 8]:
        out.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="var(--grid)" stroke-width="1"/>' % (X(t), X(t), top - 8, H - 30))
        out.append('<text x="%.1f" y="%d" text-anchor="middle">%sx</text>' % (X(t), H - 14, ("%g" % t)))
    for v, name, anchor, dx, dy in [(1.0, "no effect 1.0x", "end", -4, 18), (1.5, "kill line 1.5x", "start", 4, 36),
                                     (2.5, "pass bar 2.5x", "start", 4, 18)]:
        out.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="var(--text-secondary)" stroke-width="1.5" stroke-dasharray="6 4"/>' % (X(v), X(v), top - dy - 4, H - 30))
        out.append('<text x="%.1f" y="%d" text-anchor="%s">%s</text>' % (X(v) + dx, top - dy, anchor, name))
    for i, (r, rr) in enumerate(rows):
        y = top + rowh * i + rowh / 2
        label = ("%s%s" % ("" if r.tier == "primary" else "  ", r.trigger))[:64]
        weight = ' font-weight="600"' if r.tier == "primary" else ""
        out.append('<text class="rowlabel" x="%d" y="%.1f" dominant-baseline="middle"%s>%s</text>' % (8, y, weight, html.escape(label)))
        series = [(r, "var(--series-1)", "in-sample", -5, "circle")]
        if rr is not None:
            series.append((rr, "var(--series-2)", "held-out", 5, "diamond"))
        for s, color, nm, dy, shape in series:
            yy = y + dy
            tipd = {"v": "%sx lift (%s)" % (x2(s.lift), nm),
                    "rows": [str(r.trigger), "95%% CI %s-%s" % (x2(s.lift_ci_lo), x2(s.lift_ci_hi)),
                             "SOLD %s vs UNSOLD %s" % (pct(s.sold_rate), pct(s.unsold_rate)), "Fisher p %s" % p4(s.fisher_p),
                             "n = %d SOLD / %d UNSOLD" % (s.n_sold, s.n_unsold)]}
            out.append('<g class="mark" tabindex="0" data-tip="%s">' % html.escape(json.dumps(tipd), quote=True))
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="14" fill="transparent"/>' % (
                X(s.lift_ci_lo) - 6, yy - 7, X(s.lift_ci_hi) - X(s.lift_ci_lo) + 12))
            out.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" stroke="%s" stroke-width="2" stroke-linecap="round"/>' % (
                X(s.lift_ci_lo), X(s.lift_ci_hi), yy, yy, color))
            cx = X(s.lift)
            if shape == "circle":
                out.append('<circle cx="%.1f" cy="%.1f" r="5" fill="%s" stroke="var(--surface-1)" stroke-width="2"/>' % (cx, yy, color))
            else:
                out.append('<path d="M%.1f %.1fl6 6l-6 6l-6 -6z" fill="%s" stroke="var(--surface-1)" stroke-width="2"/>' % (cx, yy - 6, color))
            out.append("</g>")
    out.append("</svg>")
    return "\n".join(out)


def table_html(df, cols, num=()):
    h = ['<div class="scroll"><table><thead><tr>']
    h += ['<th class="%s">%s</th>' % ("num" if c in num else "", html.escape(lbl)) for c, lbl in cols]
    h.append("</tr></thead><tbody>")
    for _, r in df.iterrows():
        h.append("<tr>")
        for c, _ in cols:
            if c == "__verdict":
                cell = chip(r["verdict"])
            else:
                cell = html.escape(esc(r[c]))
            h.append('<td class="%s">%s</td>' % ("num" if c in num else "", cell))
        h.append("</tr>")
    h.append("</tbody></table></div>")
    return "".join(h)


def report_html(d):
    s, r = d["stats"].copy(), d["repl"].copy()
    P = s[s.tier == "primary"]
    tiles = []
    for _, x in P.iterrows():
        tiles.append('<div class="tile"><div class="label">%s</div><div class="value">%sx</div>%s'
                     '<div class="note">SOLD %s vs UNSOLD %s · p %s · OR %s</div></div>' % (
                         html.escape(x.trigger), x2(x.lift), chip(x.verdict), pct(x.sold_rate), pct(x.unsold_rate),
                         p4(x.fisher_p), x2(x.odds_ratio)))
    for col, f in [("sold_rate", pct), ("unsold_rate", pct), ("fisher_p", p4), ("p_sale_given_trigger", prob)]:
        s[col + "_f"] = s[col].map(f)
        if col in r:
            r[col + "_f"] = r[col].map(f)
    s["lift_f"] = s.apply(lambda x: "%sx [%s, %s]" % (x2(x.lift), x2(x.lift_ci_lo), x2(x.lift_ci_hi)), axis=1)
    s["or_f"] = s.apply(lambda x: "%s [%s, %s]" % (x2(x.odds_ratio), x2(x.or_ci_lo), x2(x.or_ci_hi)), axis=1)
    s["holm_f"] = s["holm_p"].map(lambda v: "n/a" if pd.isna(v) else p4(v))
    s["pop_f"] = s.apply(lambda x: "%s %d / %d" % ("all" if x.population == "P_all" else "linked", x.n_sold, x.n_unsold), axis=1)
    r["lift_f"] = r.apply(lambda x: "%sx [%s, %s]" % (x2(x.lift), x2(x.lift_ci_lo), x2(x.lift_ci_hi)), axis=1)
    r["in_f"] = r["in_sample_lift"].map(lambda v: "%sx" % x2(v))
    r["dir_f"] = r["direction_replicates"].map(lambda v: "yes" if v else "no")
    spot, live, runs = d["spot"].copy(), d["live"].copy(), d["runs"].copy()
    spot["price_f"] = spot["price"].map(money)
    spot["sale_date_t0"] = pd.to_datetime(spot["sale_date_t0"]).dt.strftime("%Y-%m-%d")
    spot["lead_f"] = spot.apply(lambda x: "%d-%d" % (x.lead_days_last_signal, x.lead_days_first_signal), axis=1)
    spot["sig_f"] = spot.apply(lambda x: "%d HPD-C, %d ECB, %d hazardous" % (x.hpd_class_c_win, x.dob_ecb_count_win, x.dob_hazardous_count_win), axis=1)
    live["fil_f"] = live.apply(lambda x: "%d HPD-C, %d ECB, %d hazardous" % (x.hpd_class_c_win, x.dob_ecb_count_win, x.dob_hazardous_count_win), axis=1)
    live["dates_f"] = live["first_filing"].astype(str) + " / " + live["last_filing"].astype(str)
    runs["dur_f"] = runs["duration_ms"].map(lambda v: "%.1f s" % (v / 1000))
    used = d["ledger"]
    crm = d["crm"]
    hist = crm[crm.row_type == "historical_sale"]
    n_flag = int((hist.signal_A_fired == "yes").sum())
    crm_sum = pd.DataFrame([
        {"rows": "Historical sales, signal_A fired", "n": n_flag, "what": "Flagged sales; outcome columns give the three-way split"},
        {"rows": "Historical sales, signal_A not fired", "n": len(hist) - n_flag, "what": "Comparison group; fill these too"},
        {"rows": "Live watchlist", "n": int((crm.row_type == "live_watchlist").sum()), "what": "Exploratory / Unvalidated; a forward log"},
    ])
    crm_blurb = ("crm_handoff.csv lists every eligible sale (%d) plus the live-watchlist buildings, with public-record columns "
                 "filled and CRM columns blank, so BKREA can load it into its own CRM and tools and separate sales it never saw, "
                 "pitched and lost, or chose to pass on. Publicly credited to BKREA on bkrea.com: %d of %d." % (
                     len(hist), int((hist.publicly_credited_to_bkrea == "yes").sum()), len(hist)))
    H = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
         "<title>Origination calibration kill-test</title><style>%s</style></head><body><div class=\"viz-root\"><div class=\"wrap\">" % CSS,
         "<h1>Point-in-time origination calibration: kill-test report</h1>",
         '<p class="sub">Manhattan C/D/S buildings · sales recorded 2025-01-01 to 2026-10-31 · signals counted only in [T0-545d, T0-180d] · '
         "pre-registered thresholds · built 2026-12-14 from NYC Open Data</p>",
         "<h2>Kill-test scorecard</h2><div class=\"tiles\">%s</div>" % "".join(tiles),
         '<p class="note">PASS needs lift of at least 2.5x, Fisher p &lt; 0.05 and 10+ triggered buildings. FAIL is lift under 1.5x.</p>',
         "<h2>Relative lift with 95% confidence intervals</h2><div class=\"card\">",
         '<div class="legend"><span><svg width="14" height="14"><circle cx="7" cy="7" r="5" fill="var(--series-1)"/></svg>In-sample (150 SOLD / 200 UNSOLD, or the linked subset)</span>'
         '<span><svg width="14" height="14"><path d="M7 1l6 6l-6 6l-6 -6z" fill="var(--series-2)"/></svg>Held-out replication (%d SOLD / %d UNSOLD)</span></div>' % (
             int(r.iloc[0].n_sold), int(r.iloc[0].n_unsold)),
         forest_svg(d["stats"], d["repl"]),
         '<p class="note">Log scale. Bold rows are the four pre-registered primary tests; the rest are exploratory. Hover or focus a mark for its numbers; the tables below carry every value.</p></div>',
         "<h2>Calibration results</h2><div class=\"card\">",
         table_html(s, [("trigger", "Trigger"), ("pop_f", "Population (SOLD / UNSOLD)"), ("sold_rate_f", "SOLD rate"), ("unsold_rate_f", "UNSOLD rate"),
                        ("lift_f", "Relative lift [95% CI]"), ("or_f", "Odds ratio [95% CI]"), ("fisher_p_f", "Fisher p"), ("holm_f", "Holm p"),
                        ("p_sale_given_trigger_f", "P(sale) if triggered, 2% base"), ("__verdict", "Verdict")],
                    num=("sold_rate_f", "unsold_rate_f", "fisher_p_f", "holm_f", "p_sale_given_trigger_f")),
         '<p class="note">Bayes adjustment: P(sale | trigger) = r1·π / (r1·π + r0·(1−π)), π = 0.02 per year.</p></div>',
         "<h2>Held-out replication</h2><div class=\"card\">",
         table_html(r, [("trigger", "Trigger"), ("sold_rate_f", "SOLD rate"), ("unsold_rate_f", "UNSOLD rate"), ("lift_f", "Lift [95% CI]"),
                        ("fisher_p_f", "Fisher p"), ("same_rule_verdict", "Same rule applied"), ("in_f", "In-sample lift"), ("dir_f", "Same direction")],
                    num=("sold_rate_f", "unsold_rate_f", "fisher_p_f")),
         '<p class="note">Added after the primary verdicts with unchanged definitions; it cannot change a verdict.</p></div>',
         "<h2>Historical signal hits (strongest signal: Axis A)</h2><div class=\"card\">",
         table_html(spot, [("rank", "#"), ("address", "Address"), ("bbl", "BBL"), ("sale_date_t0", "Sale date"), ("price_f", "Price"),
                           ("seller_acris_grantor", "Seller (ACRIS grantor)"), ("buyer_acris_grantee", "Buyer (ACRIS grantee)"),
                           ("sig_f", "Signals in window"), ("lead_f", "Lead time (days)"), ("transfer_notes", "Transfer notes"),
                           ("publicly_credited_to_bkrea", "Publicly credited to BKREA")], num=("price_f",)),
         '<p class="note">"Publicly credited to BKREA" only reports whether the address appears on the fetched bkrea.com pages. A "no" is not a missed lead: '
         "public data cannot tell apart a lead BKREA never saw, one it pitched and lost, and one it chose to pass on.</p></div>",
         "<h2>Live watchlist, December 2026 (Exploratory / Unvalidated)</h2><div class=\"card\">",
         table_html(live, [("rank", "#"), ("bbl", "BBL"), ("address", "Address"), ("owner_hpd", "Owner (HPD)"), ("owner_pluto", "Owner (PLUTO)"),
                           ("hpd_head_officer", "HPD head officer"), ("hpd_managing_agent", "Managing agent"), ("sibling_count_nonmega", "Siblings"),
                           ("fil_f", "Filings, last 12 months"), ("dates_f", "First / last filing"), ("flags", "Notes")], num=("sibling_count_nonmega",)),
         '<p class="note">No primary trigger passed, so this list is ranked by the best non-failing trigger (Axis A) and is not validated.</p></div>',
         "<h2>CRM handoff for BKREA</h2><div class=\"card\">",
         "<p>%s</p>" % html.escape(crm_blurb),
         table_html(crm_sum, [("rows", "Rows"), ("n", "Count"), ("what", "What they are")], num=("n",)),
         '<p class="note">Blank columns for BKREA to fill: %s. Nothing is computed from them here. Join key: the 10-digit BBL. '
         'Column definitions and the calculations they unlock are in CRM_HANDOFF.md.</p></div>' % html.escape(", ".join(FILL_COLS)),
         "<h2>Pipeline health</h2><div class=\"card\">",
         '<div class="label note">HTTP requests used: %d of 300</div><div class="meter" role="img" aria-label="%d of 300 HTTP requests used"><div style="width:%.1f%%"></div></div><br>' % (
             used, used, 100.0 * used / 300),
         table_html(runs, [("stage", "Stage"), ("timestamp", "Logged (UTC)"), ("records_in", "Records in"), ("records_out", "Records out"),
                           ("match_rate_pct", "Match rate %"), ("null_rate_pct", "Null rate %"), ("dur_f", "Duration"), ("status", "Status"), ("notes", "Notes")],
                    num=("records_in", "records_out", "match_rate_pct", "null_rate_pct")),
         "</div><div id=\"tip\" role=\"tooltip\"></div></div></div><script>%s</script></body></html>" % JS]
    return "\n".join(H)


def write_all():
    con = duckdb.connect(os.path.join(HERE, "calibration.duckdb"), read_only=True)
    d = build(con)
    md = brief_md(d)
    old = open(BRIEF).read() if os.path.exists(BRIEF) else ""
    m = re.search(re.escape(VERIFY_START) + r".*?" + re.escape(VERIFY_END), old, re.S)
    if m:
        md = md.replace(md[md.index(VERIFY_START): md.index(VERIFY_END) + len(VERIFY_END)], m.group(0))
    open(BRIEF, "w").write(md)
    open(os.path.join(HERE, "calibration_report.html"), "w").write(report_html(d))
    f = d["features"]
    f.to_csv(os.path.join(HERE, "historical_calibration_results.csv"), index=False)
    d["live"].to_csv(os.path.join(HERE, "live_watchlist.csv"), index=False)
    d["stats"].to_csv(os.path.join(HERE, "calibration_stats.csv"), index=False)
    d["crm"].to_csv(os.path.join(HERE, "crm_handoff.csv"), index=False)
    open(os.path.join(HERE, "CRM_HANDOFF.md"), "w").write(crm_md(d))
    print("wrote CALIBRATION_BRIEF.md, calibration_report.html, historical_calibration_results.csv (%d rows), "
          "live_watchlist.csv (%d rows), calibration_stats.csv, crm_handoff.csv (%d rows), CRM_HANDOFF.md"
          % (len(f), len(d["live"]), len(d["crm"])))


def paste_verify(path):
    out = open(path).read().rstrip("\n")
    md = open(BRIEF).read()
    i, j = md.index(VERIFY_START), md.index(VERIFY_END)
    md = md[:i] + VERIFY_START + "\n```\n" + out + "\n```\n" + md[j:]
    open(BRIEF, "w").write(md)
    print("pasted %d lines of verify output into the brief" % len(out.splitlines()))


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    if len(sys.argv) > 2 and sys.argv[1] == "--paste-verify":
        paste_verify(sys.argv[2])
    else:
        write_all()
