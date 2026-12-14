"""Builds every deliverable from radar.duckdb (no network, no LLM):

    top_10_landlords.csv, tier_a_closed_landlords.csv, report.html, MORNING_BRIEF.md
    + DuckDB tables brief_metrics (every headline number with the SQL that produced it) and risk_briefs.

Risk briefs are two sentences assembled only from the row's own verified fields.
"""
import html
import json
import os
import re
from datetime import datetime, timezone

import duckdb

from pipeline import (CANNIBALIZATION_CAP, norm_street, GEOSEARCH_MIN_CONFIDENCE, INSTITUTIONAL_KEYWORDS, MEGA_TOWER_SF,
                      PERMUTATION_DRAWS, PERMUTATION_SEED, SBUX_PROXY_SF, SIBLING_RADIUS_MI, W_CANNIBALIZATION,
                      W_CONCENTRATION, W_FIT)
from http_client import DELAY_S, MAX_CALLS

HERE = os.path.dirname(os.path.abspath(__file__))
CHAIN = {"SBUX": "Starbucks", "CVS": "CVS"}
VERIFY_START, VERIFY_END = "<!-- VERIFY_OUTPUT_START -->", "<!-- VERIFY_OUTPUT_END -->"

METRICS = [  # name, SQL (single value), format
    ("run_id", "SELECT run_id FROM run_meta", "s"),
    ("mode", "SELECT mode FROM run_meta", "s"),
    ("finished_utc", "SELECT finished_utc FROM run_meta", "s"),
    ("http_calls", "SELECT http_calls FROM run_meta", "i"),
    ("cache_hits", "SELECT cache_hits FROM run_meta", "i"),
    ("stages_ok", "SELECT COUNT(*) FROM pipeline_runs WHERE status IN ('ok', 'partial')", "i"),
    ("stages_total", "SELECT COUNT(*) FROM pipeline_runs", "i"),
    ("dohmh_rows", "SELECT COUNT(*) FROM raw_dohmh", "i"),
    ("sbux_unique", "SELECT COUNT(*) FROM starbucks_dohmh", "i"),
    ("sbux_open", "SELECT COUNT(*) FROM store_locations WHERE chain = 'SBUX' AND status = 'open'", "i"),
    ("dohmh_latest_inspection", "SELECT CAST(CAST(max(last_inspection_date) AS DATE) AS VARCHAR) FROM starbucks_dohmh WHERE last_inspection_date > DATE '1901-01-01'", "s"),
    ("closures_cited", "SELECT COUNT(*) FROM closed_starbucks", "i"),
    ("closures_in_dohmh", "SELECT COUNT(DISTINCT store_key) FROM closure_matches", "i"),
    ("closures_geocoded", "SELECT COUNT(bbl) FROM closed_starbucks", "i"),
    ("nys_rows", "SELECT COUNT(*) FROM raw_nys_cvs", "i"),
    ("cvs_stores", "SELECT COUNT(*) FROM cvs_nys", "i"),
    ("sbux_bbls", "SELECT COUNT(DISTINCT bbl) FROM store_locations WHERE chain = 'SBUX' AND bbl IS NOT NULL", "i"),
    ("cvs_bbls", "SELECT COUNT(DISTINCT bbl) FROM store_locations WHERE chain = 'CVS' AND bbl IS NOT NULL", "i"),
    ("geocode_requests", "SELECT (SELECT COUNT(*) FROM geosearch_results) + (SELECT COUNT(*) FROM geosearch_exceptions)", "i"),
    ("geocode_accepted", "SELECT COUNT(*) FROM geosearch_results", "i"),
    ("geocode_exceptions", "SELECT COUNT(*) FROM geosearch_exceptions", "i"),
    ("geocode_exact", "SELECT COUNT(*) FROM geosearch_results WHERE match_type = 'exact'", "i"),
    ("geocode_fallback_ok", "SELECT COUNT(*) FROM geosearch_results WHERE match_type IS DISTINCT FROM 'exact'", "i"),
    ("geocode_fallback_rejected", "SELECT COUNT(*) FROM geosearch_exceptions WHERE reason = 'fallback_address_mismatch'", "i"),
    ("geocode_points_only", "SELECT COUNT(*) FROM geosearch_exceptions WHERE point_use IS NOT NULL", "i"),
    ("sbux_not_manhattan", "SELECT COUNT(*) FROM geosearch_exceptions WHERE chain = 'SBUX' AND reason = 'not_manhattan'", "i"),
    ("sbux_open_no_coords", "SELECT COUNT(*) FROM store_locations WHERE chain = 'SBUX' AND status = 'open' AND lat IS NULL", "i"),
    ("pluto_queried", "SELECT records_in FROM pipeline_runs WHERE stage = 'pluto_join'", "i"),
    ("pluto_store_bbls", "SELECT COUNT(DISTINCT bbl) FROM store_locations WHERE bbl IS NOT NULL", "i"),
    ("pluto_matched", "SELECT COUNT(*) FROM pluto_lots", "i"),
    ("pluto_store_lots", "SELECT COUNT(DISTINCT bbl) FROM store_lots WHERE pluto_matched", "i"),
    ("pluto_audit_lots", "SELECT COUNT(*) FROM pluto_lots WHERE bbl NOT IN (SELECT bbl FROM store_lots WHERE bbl IS NOT NULL)", "i"),
    ("exempt_x_lots", "SELECT COUNT(DISTINCT bbl) FROM excluded_institutional WHERE reason LIKE 'PLUTO ownertype X%'", "i"),
    ("cvs_missing_sqft", "SELECT COUNT(*) - COUNT(nys_sqft) FROM cvs_nys", "i"),
    ("cvs_median_sqft", "SELECT median(nys_sqft) FROM cvs_nys", "i"),
    ("sens_comarea_rows", "SELECT COUNT(*) FROM tier_b_top10 WHERE exposure_basis LIKE 'PLUTO comarea%'", "i"),
    ("sens_top10_kept", "SELECT COUNT(*) FROM tier_b_top10 WHERE rank_if_comarea_replaced_by_proxy <= 10", "i"),
    ("building_basis_rows", "SELECT COUNT(*) FROM tier_b_top10 WHERE basis_level = 'building'", "i"),
    ("geo_conf_exact", "SELECT list(DISTINCT confidence ORDER BY confidence) FROM (SELECT match_type, confidence FROM geosearch_results UNION ALL SELECT match_type, confidence FROM geosearch_exceptions) WHERE match_type = 'exact' AND confidence IS NOT NULL", "g"),
    ("geo_conf_fallback", "SELECT list(DISTINCT confidence ORDER BY confidence) FROM (SELECT match_type, confidence FROM geosearch_results UNION ALL SELECT match_type, confidence FROM geosearch_exceptions) WHERE match_type = 'fallback' AND confidence IS NOT NULL", "g"),
    ("cvs_sqft_reported", "SELECT COUNT(nys_sqft) FROM cvs_nys", "i"),
    ("cvs_sqft_round500", "SELECT COUNT(*) FILTER (WHERE nys_sqft % 500 = 0) FROM cvs_nys", "i"),
    ("cvs_common_sqft", "SELECT list(nys_sqft ORDER BY n DESC, nys_sqft) FROM (SELECT nys_sqft, COUNT(*) AS n FROM cvs_nys WHERE nys_sqft IS NOT NULL GROUP BY 1 ORDER BY n DESC, nys_sqft LIMIT 3)", "l"),
    ("condo_lots", "SELECT COUNT(DISTINCT bbl) FROM excluded_condos", "i"),
    ("condo_stores", "SELECT COUNT(*) FROM excluded_condos", "i"),
    ("inst_lots", "SELECT COUNT(DISTINCT bbl) FROM excluded_institutional", "i"),
    ("inst_stores", "SELECT COUNT(*) FROM excluded_institutional", "i"),
    ("eligible_lots", "SELECT COUNT(DISTINCT bbl) FROM eligible_store_lots", "i"),
    ("scored_stores", "SELECT COUNT(*) FROM scored_stores", "i"),
    ("tier_a_rows", "SELECT COUNT(*) FROM tier_a", "i"),
    ("tier_a_excluded", "SELECT COUNT(*) FROM tier_a_excluded", "i"),
    ("tier_b_rows", "SELECT COUNT(*) FROM tier_b_top10", "i"),
    ("tier_b_sbux", "SELECT COUNT(*) FROM tier_b_top10 WHERE chain = 'SBUX'", "i"),
    ("tier_b_cvs", "SELECT COUNT(*) FROM tier_b_top10 WHERE chain = 'CVS'", "i"),
    ("sbux_open_within_radius_pct", "SELECT 100.0 * avg(CASE WHEN nn_current_mi < %s THEN 1 ELSE 0 END) FROM nearest_sibling n JOIN store_locations s USING (chain, store_id) WHERE chain = 'SBUX' AND s.status = 'open' AND nn_current_mi IS NOT NULL" % SIBLING_RADIUS_MI, "p"),
    ("cvs_open_within_radius_pct", "SELECT 100.0 * avg(CASE WHEN nn_current_mi < %s THEN 1 ELSE 0 END) FROM nearest_sibling WHERE chain = 'CVS' AND nn_current_mi IS NOT NULL" % SIBLING_RADIUS_MI, "p"),
    ("sc_n_closed", "SELECT n_closed FROM sanity_check", "i"),
    ("sc_n_open", "SELECT n_open FROM sanity_check", "i"),
    ("sc_median_closed", "SELECT median_closed_mi FROM sanity_check", "d"),
    ("sc_median_open", "SELECT median_open_mi FROM sanity_check", "d"),
    ("sc_mean_closed", "SELECT mean_closed_mi FROM sanity_check", "d"),
    ("sc_mean_open", "SELECT mean_open_mi FROM sanity_check", "d"),
    ("sc_pct_closed_radius", "SELECT pct_closed_within_quarter_mile FROM sanity_check", "p"),
    ("sc_pct_open_radius", "SELECT pct_open_within_quarter_mile FROM sanity_check", "p"),
    ("sc_p_value", "SELECT permutation_p_one_sided FROM sanity_check", "3"),
]


def fi(x):
    return "n/a" if x is None or x != x else "{:,.0f}".format(x)


def fd(x):
    return "n/a" if x is None or x != x else "%.3f" % x


def fp(x):
    return "n/a" if x is None or x != x else "%.1f" % x


def fmt(v, kind):
    if v is None:
        return "n/a"
    return {"i": fi, "d": fd, "p": fp, "3": lambda z: "%.3f" % z, "s": str,
            "l": lambda z: ", ".join(fi(x) for x in z), "g": lambda z: ", ".join("%g" % x for x in z) or "n/a"}[kind](v)


def compute_metrics(con):
    out = {}
    for name, sql, kind in METRICS:
        v = con.execute(sql).fetchall()[0][0]
        out[name] = {"raw": v, "display": fmt(v, kind), "sql": sql}
    return out


def _floors(x):
    return None if x is None or x != x or x <= 0 else ("%g" % x)


# Building-class wording from the NYC DOF code list cited in the brief (digit-free on purpose).
CLASS_DESC = {"J8": "multiplex picture theatre", "H2": "full-service hotel", "H3": "limited-service hotel",
              "C7": "walk-up apartment building with stores", "D4": "elevator co-op",
              "D6": "elevator apartment building with stores", "K1": "one-story retail building",
              "K2": "multi-story retail building", "K4": "mainly retail building with other uses"}


def plural(n, one, many):
    return "%s %s" % (n, one if str(n) == "1" else many)


def same_address(a, b):
    """True when two addresses name the same house number and (normalized) street."""
    pa, pb = (a or "").strip().split(" ", 1), (b or "").strip().split(" ", 1)
    if len(pa) < 2 or len(pb) < 2:
        return (a or "").strip().upper() == (b or "").strip().upper()
    return pa[0] == pb[0] and norm_street(pa[1]) == norm_street(pb[1])


def basis_clause(r):
    b, pct, area = r["exposure_basis"], fp(r["concentration_pct"]), fi(r["bldgarea"])
    over = (r["basis_sf"] or 0) > (r["bldgarea"] or 0)
    if b.startswith("NYS"):
        if over:
            return ("NYS licenses the CVS at %s sf, more than PLUTO's %s sf for the whole building, so its share is "
                    "capped at 100%%" % (fi(r["nys_sqft"]), area))
        return "NYS licenses the CVS at %s sf, %s%% of the building's %s sf" % (fi(r["nys_sqft"]), pct, area)
    if b.startswith("PLUTO retailarea"):
        return ("PLUTO counts %s sf of retail space, %s%% of the building's %s sf (all retail in the building, "
                "not this store alone)" % (fi(r["retailarea"]), pct, area))
    if b.startswith("PLUTO comarea"):
        return ("PLUTO records no retail area, so the spec's fallback counts all %s sf of commercial space (%s%% of "
                "the building), which overstates one store's share" % (fi(r["comarea"]), pct))
    if r.get("chain") == "CVS":
        return ("NYS lists no square footage for this CVS, so the Manhattan CVS median of %s sf stands in "
                "(an estimated %s%% of the building's %s sf)" % (fi(r["basis_sf"]), pct, area))
    return ("PLUTO records no retail or commercial area, so a %s sf Starbucks proxy stands in "
            "(an estimated %s%% of the building's %s sf)" % (fi(r["basis_sf"]), pct, area))


def a_an(num_text):
    lead = num_text.split(",")[0]
    return "an" if lead.startswith("8") or lead in ("11", "18") else "a"


def building_phrase(r):
    fl = _floors(r["numfloors"])
    area = fi(r["bldgarea"])
    cls = r["bldgclass"]
    return "%s %s sf%s %s (class %s)" % (a_an(area), area, (", %s-floor" % fl) if fl else "",
                                         CLASS_DESC.get(cls, "building"), cls)


def store_at(r):
    """Store address, plus the lot's PLUTO address when it is a different address."""
    s, p = (r.get("store_address") or "").strip(), (r.get("pluto_address") or "").strip()
    return s if not p or same_address(s, p) else "%s (lot address %s)" % (s, p)


def brief_tier_b(r):
    chain = CHAIN[r["chain"]]
    where_store = "" if same_address(r["store_address"], r["pluto_address"]) else " at %s" % r["store_address"]
    s1 = "%s owns %s (BBL %s), %s that houses the %s%s; %s." % (
        r["ownername"], r["pluto_address"], r["bbl"], building_phrase(r), chain, where_store, basis_clause(r))
    where = "inside" if r["nearest_sibling_mi"] < SIBLING_RADIUS_MI else "outside"
    alt = r.get("rank_if_comarea_replaced_by_proxy")
    sens = ""
    if r["exposure_basis"].startswith("PLUTO comarea") and alt is not None and alt == alt:
        sens = " With a %s sf proxy instead, this lot would rank %d." % (fi(SBUX_PROXY_SF), alt)
    s2 = ("The nearest other %s is %s mi away, %s the %s mi overlap radius; lease expiry is not public.%s" % (
        chain, fd(r["nearest_sibling_mi"]), where, SIBLING_RADIUS_MI, sens))
    return s1 + " " + s2


def brief_tier_a(r):
    s1 = "%s owns %s (BBL %s), %s, where the Starbucks at %s closed in the Sept 2026 wave." % (
        r["ownername"], r["pluto_address"], r["bbl"], building_phrase(r), r["closed_store_address"].split(",")[0])
    clause = basis_clause(r)
    s2 = "%s%s; whether that space has been re-let since the closure is unverified, so it is the first question to ask." % (
        clause[0].upper(), clause[1:])
    return s1 + " " + s2


def rows(con, sql):
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def load_overrides(mode):
    """Hand-written briefs (risk_brief_overrides.json: {"<bbl>": "text"}), only for live or replayed data."""
    p = os.path.join(HERE, "risk_brief_overrides.json")
    if mode == "mock" or not os.path.exists(p):
        return {}
    return {k: v for k, v in json.load(open(p)).items() if not k.startswith("_")}


_NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])")


def numbers_in_row(text, row, extra=()):
    """True when every number in text appears among the row's own values (or extra), at the precision written."""
    pool = set()
    for v in list(row.values()) + list(extra):
        if v is None or isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            if v == v:
                pool.add(float(v))
            continue
        for t in _NUM.findall(str(v)):
            pool.add(float(t.replace(",", "")))
    for t in _NUM.findall(text):
        t2 = t.replace(",", "")
        val, dec = float(t2), (len(t2.split(".")[1]) if "." in t2 else 0)
        if not any(round(x, dec) == round(val, dec) for x in pool):
            return False
    return True


def pick_brief(overrides, r, template, extra):
    """The hand-written brief when it still matches this row's numbers, else the generated one."""
    text = overrides.get(r["bbl"])
    if text and numbers_in_row(text, r, extra):
        return text, "override"
    if text:
        print("  note: the hand-written brief for BBL %s no longer matches its row; using the generated one" % r["bbl"])
    return template(r), "template"


# ---------------------------------------------------------------------------------------------- markdown
def md_table(headers, body):
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(esc(c) for c in row) + " |" for row in body]
    return "\n".join(lines)


def build_brief(con, m, sig, tier_a, tier_a_x, tier_b, runs, sc, exc_reasons, raw_fetch, geo_x):
    M = lambda k: m[k]["display"]
    mode = M("mode")
    mock = mode == "mock"
    bibn = lambda u: m["_bib"].index(u) + 1
    out = []
    out.append("# MORNING BRIEF: Retail Anchor Distress Radar (Manhattan, Starbucks + CVS)\n")
    if mock:
        out.append("> **⚠️ MOCK_OFFLINE: NOT REAL DATA.** Every owner, BBL, square footage, distance and score in the "
                   "tables below is synthetic fixture data (owners are literally named `MOCK_OFFLINE …`, BBLs sit in "
                   "tax blocks that do not exist). The build container's network refused all four NYC/NY endpoints. "
                   "Run `./run_live.sh` on your MacBook to rebuild this file, `report.html` and both CSVs from the "
                   "live APIs. The corporate context and citations below **are** real and verified.\n")
    else:
        out.append("> **LIVE PUBLIC DATA.** Pulled from NYC Open Data, data.ny.gov and NYC GeoSearch (%s). "
                   "This build ran in `%s` mode: %s HTTP calls this run, %s responses read from the saved pull in "
                   "`data/raw/` (each checked against its SHA-256 in `data/raw/index.tsv`).\n" % (
                       raw_fetch, mode, M("http_calls"), M("cache_hits")))
    out.append("Generated %s UTC · run `%s` · mode **%s**\n" % (M("finished_utc"), M("run_id"),
                                                             "MOCK_OFFLINE" if mock else mode.upper()))
    # --- executive summary
    p = sc.get("permutation_p_one_sided") if sc else None
    signif = p is not None and p < 0.05
    out.append("## Executive summary\n")
    out.append("- **What succeeded:** all %s of %s pipeline stages finished and logged to `pipeline_runs`. "
               "Starbucks: %s DOHMH inspection rows collapsed to %s unique stores (%s still open after removing the "
               "cited closures). CVS: %s NYS retail-food licenses. Unique Manhattan BBLs resolved: **%s Starbucks, "
               "%s CVS**. The corporate context is verified against primary sources (Starbucks' own letters, AP, "
               "Forbes, Healthcare Dive) and cited below." % (
                   M("stages_ok"), M("stages_total"), M("dohmh_rows"), M("sbux_unique"), M("sbux_open"),
                   M("cvs_stores"), M("sbux_bbls"), M("cvs_bbls")))
    if mock:
        adapted = ("the build container's cloud network refused all four endpoints (HTTP 403 at the proxy), so the "
                   "pipeline and `verify.py` were built and tested on a labeled MOCK_OFFLINE fixture and `run_live.sh` "
                   "was added for a one-command live run")
    elif mode == "replay":
        adapted = ("the first build session's cloud environment refused the NYC/NY hosts (HTTP 403 at its proxy), so "
                   "a second session on the project's Franchise Vertical environment made the live pull, and this "
                   "brief was rebuilt from that saved pull with zero network calls")
    else:
        adapted = "the live pull ran directly from this machine"
    retries = [r["notes"] for r in runs if "retried" in (r.get("notes") or "")]
    if retries:
        adapted += "; query adaptations logged in `pipeline_runs`: " + " / ".join(retries)
    out.append("- **What adapted:** %s. GeoSearch scored its *fallback* matches %s, so the spec's confidence ≥ %s "
               "gate cannot tell a right fallback from a wrong one; a fallback now also needs the query's house "
               "number and street. GeoSearch accepted %s of %s lookups (%s exact, %s address-checked fallbacks); "
               "%s that passed the confidence gate but named a different address were rejected (see Data quality "
               "notes)." % (adapted, M("geo_conf_fallback"), GEOSEARCH_MIN_CONFIDENCE, M("geocode_accepted"),
                            M("geocode_requests"), M("geocode_exact"), M("geocode_fallback_ok"),
                            plural(M("geocode_fallback_rejected"), "fallback", "fallbacks")))
    out.append("- **Exclusions before ranking:** of %s store lots found in PLUTO, **%s condo lots** (%s store rows) "
               "and **%s institutional, tax-exempt or mega-tower lots** (%s store rows) were removed; **%s private "
               "lots** remained." % (M("pluto_store_lots"), M("condo_lots"), M("condo_stores"), M("inst_lots"),
                                      M("inst_stores"), M("eligible_lots")))
    out.append("- **Sanity check:** %s; %s (one-sided permutation p = %s)." % (
        sc["verdict"] if sc else "not computed",
        "statistically significant" if signif else "**not statistically significant**", M("sc_p_value")))
    out.append("- **Leads:** Tier A has %s private landlords of the %s cited Sept 2026 closures (%s more were "
               "excluded, with reasons). Tier B ranks the top %s open-store landlords (%s Starbucks, %s CVS)." % (
                   M("tier_a_rows"), M("closures_cited"), M("tier_a_excluded"), M("tier_b_rows"), M("tier_b_sbux"),
                   M("tier_b_cvs")))
    fragile = ["rank %s (%s) falls to #%s" % (r["rank"], r["store_address"], r["rank_if_comarea_replaced_by_proxy"])
               for r in tier_b if r["exposure_basis"].startswith("PLUTO comarea")
               and r.get("rank_if_comarea_replaced_by_proxy") is not None]
    out.append("- **Read before quoting a rank:** %s of the %s Tier B shares are building-level PLUTO figures "
               "(the building's whole retail or commercial area), not the store's own space. %s PLUTO `comarea` "
               "because `retailarea` is 0; if that step is replaced by the %s sf proxy, %s of the "
               "%s stay in the top %s%s.\n" % (
                   M("building_basis_rows"), M("tier_b_rows"),
                   plural(M("sens_comarea_rows"), "Tier B row uses", "Tier B rows use"), fi(SBUX_PROXY_SF),
                   M("sens_top10_kept"), M("tier_b_rows"), M("tier_b_rows"),
                   (" and " + "; ".join(fragile)) if fragile else ""))
    # --- sanity check
    out.append("## Empirical sanity check: did the Sept 2026 closures sit closer to a sibling?\n")
    if sc and sc.get("closed_closer") is not None:
        if sc["closed_closer"] and signif:
            read = ("Yes, and the gap is unlikely to be chance: a random draw of %s stores had a median this small "
                    "in only %s of permutations. That supports keeping the cannibalization weight." % (
                        M("sc_n_closed"), M("sc_p_value")))
        elif sc["closed_closer"]:
            read = ("Directionally yes, but not convincingly: with only %s closures, a random draw of %s stores "
                    "matches or beats that median with probability %s. Treat the cannibalization weight as a "
                    "hypothesis, not a validated predictor, and say so if Bob asks." % (
                        M("sc_n_closed"), M("sc_n_closed"), M("sc_p_value")))
        else:
            read = ("No. The closed stores did not sit closer to a sibling than the stores that stayed open "
                    "(one-sided permutation p = %s), so distance to a sibling did not explain this wave. The "
                    "cannibalization component stays in the score as a stated hypothesis, and Bob should hear "
                    "that candidly." % M("sc_p_value"))
        out.append("**%s.** %s\n" % (sc["verdict"], read))
    out.append(md_table(["Group (pre-closure network)", "Stores", "Median nearest sibling (mi)", "Mean (mi)",
                         "Share within %s mi" % SIBLING_RADIUS_MI],
                        [["Closed Sept 2026 (cited)", M("sc_n_closed"), M("sc_median_closed"), M("sc_mean_closed"),
                          M("sc_pct_closed_radius") + "%"],
                         ["Open Manhattan Starbucks", M("sc_n_open"), M("sc_median_open"), M("sc_mean_open"),
                          M("sc_pct_open_radius") + "%"]]))
    pts_only = [x for x in geo_x if x.get("point_use") and x["chain"] == "SBUX_CLOSED"]
    pt_note = ""
    if pts_only:
        pt_note = (" For this test only, %s placed at GeoSearch's nearby point (%s), because the cited address "
                   "matched no lot." % ("; ".join("%s is" % x["store_id"] for x in pts_only),
                                         "; ".join(x["label"].split(",")[0] for x in pts_only)))
    out.append("\nMethod: Haversine distance from each store to the nearest other Manhattan Starbucks in the network "
               "as it stood before the closures (open stores plus the cited closures). One-sided permutation test, "
               "%s draws, fixed seed %s, so the result is reproducible. %s open stores have no usable location "
               "and are left out.%s\n" % (fi(PERMUTATION_DRAWS), PERMUTATION_SEED, M("sbux_open_no_coords"), pt_note))
    # --- tier A
    out.append("## Tier A: immediate dark-space leads (Starbucks closed Sept 2026, private landlords)\n")
    if tier_a:
        out.append(md_table(["Closed store (as reported)", "BBL", "Owner (PLUTO)", "Bldg class", "Bldg sq ft",
                             "Exposure basis", "Share of bldg", "Nearest sibling before closure (mi)", "Score",
                             "Risk brief"],
                            [[r["closed_store_address"], r["bbl"], r["ownername"], r["bldgclass"], fi(r["bldgarea"]),
                              r["exposure_basis"], fp(r["concentration_pct"]) + "%",
                              fd(r["nearest_sibling_mi_preclosure"]), fp(r["exposure_score"]), r["risk_brief"]]
                             for r in tier_a]))
    else:
        out.append("_No cited closure resolved to a private, PLUTO-matched lot._")
    if tier_a_x:
        out.append("\nExcluded from Tier A (kept for transparency):\n")
        out.append(md_table(["Closed store (as reported)", "BBL", "Owner (PLUTO)", "Reason"],
                            [[r["as_printed"], r["bbl"] or "n/a", r["ownername"] or "n/a", r["reason"]] for r in tier_a_x]))
    # --- tier B
    out.append("\n## Tier B: top %s exposed open-store landlords\n" % M("tier_b_rows"))
    out.append(md_table(["Rank", "Chain", "Store address (lot address)", "BBL", "Owner (PLUTO)", "Bldg sq ft",
                         "Exposure basis", "Share of bldg", "Nearest sibling (mi)", "Score", "Risk brief"],
                        [[r["rank"], CHAIN[r["chain"]], store_at(r), r["bbl"], r["ownername"], fi(r["bldgarea"]),
                          r["exposure_basis"], fp(r["concentration_pct"]) + "%", fd(r["nearest_sibling_mi"]),
                          fp(r["exposure_score"]), r["risk_brief"]] for r in tier_b]))
    out.append("\nOne row per lot and one lot per owner; lots of the cited closures are excluded so Tier A and "
               "Tier B never overlap. `top_10_landlords.csv` adds the point split per component, the PLUTO class, "
               "`basis_level` (store, building or proxy) and `rank_if_comarea_replaced_by_proxy`.\n")
    # --- score
    out.append("## How the exposure score works (deterministic SQL in `pipeline.py`)\n")
    out.append("`score = 100 × (%s·C + %s·K + %s·F)`, rounded to one decimal.\n" % (W_CONCENTRATION, W_CANNIBALIZATION, W_FIT))
    out.append("- **C, anchor concentration** = basis sq ft ÷ PLUTO `bldgarea`, capped at 1. **CVS:** NYS "
               "`square_footage` (the store's own licensed area); %s of %s CVS licenses have none, and those use the "
               "Manhattan CVS median of %s sf, labeled `EST`. **Starbucks (as specified):** PLUTO `retailarea` if > 0, "
               "else `comarea` if > 0, else a %s sf proxy labeled `EST`. PLUTO areas describe the whole building, so "
               "for Starbucks C measures how retail-heavy the building is, not the store's own share." % (
                   M("cvs_missing_sqft"), M("cvs_stores"), M("cvs_median_sqft"), fi(SBUX_PROXY_SF)))
    out.append("- **K, spatial cannibalization** = min(1 ÷ miles to the nearest open same-brand store, %s) ÷ %s, "
               "so a sibling within a tenth of a mile scores the maximum." % (fi(CANNIBALIZATION_CAP), fi(CANNIBALIZATION_CAP)))
    out.append("- **F, private mid-market fit** = 1 − `bldgarea` ÷ %s: the smaller the building, the more one "
               "anchor matters to the owner's income." % fi(MEGA_TOWER_SF))
    out.append("- **Hygiene, applied before scoring:** condos (`bldgclass` R*, owner null, `UNAVAILABLE OWNER`, or "
               "owner containing CONDO) and institutional lots (`bldgarea` > %s sf, PLUTO `ownertype` C/M/O "
               "(public) or X (fully tax-exempt: %s here), or a government, university, hospital or REIT "
               "keyword; the full list is `INSTITUTIONAL_KEYWORDS` in `pipeline.py`). Co-ops stay in: the co-op "
               "corporation owns and leases the retail space. Lots with no `bldgarea` cannot be scored and are "
               "skipped.\n" % (fi(MEGA_TOWER_SF), plural(M("exempt_x_lots"), "lot", "lots")))
    # --- data quality
    out.append("## Data quality notes\n")
    out.append("- **GeoSearch lookups not used.** GeoSearch v2 labels each match `exact` or `fallback`; in this "
               "pull exact matches carried confidence %s and fallbacks %s. A fallback is accepted only when "
               "its house number and street equal the query's (after normalizing abbreviations, ordinal "
               "suffixes and aliases such as B'WAY for BROADWAY). The rejected lookups:\n" % (
                   M("geo_conf_exact"), M("geo_conf_fallback")))
    if geo_x:
        out.append(md_table(["Chain", "Store", "Query sent", "GeoSearch returned", "Reason", "Handling"],
                            [["Starbucks (closed)" if x["chain"] == "SBUX_CLOSED" else CHAIN.get(x["chain"], x["chain"]),
                              x["store_id"], x["query_text"].replace(", Manhattan, NY", ""),
                              (x["label"] or "no match").split(",")[0] + (
                                  " (%s)" % x["borough"] if x.get("borough") and x["borough"] != "Manhattan" else ""),
                              x["reason"],
                              x["handling"]] for x in geo_x]))
    out.append("\n- **DOHMH quirks.** %s Starbucks filed under boro Manhattan geocoded to another borough (see the "
               "table above), and %s open stores have no usable location at all; they stay out of the distance test "
               "and the rankings." % (M("sbux_not_manhattan"), M("sbux_open_no_coords")))
    over = [r for r in tier_b if r["chain"] == "CVS" and (r["basis_sf"] or 0) > (r["bldgarea"] or 0)]
    out.append("- **NYS square footage** is rounded (%s of %s reported values are multiples of 500 sf; the most "
               "common are %s) and missing for %s of %s CVS licenses.%s" % (
                   M("cvs_sqft_round500"), M("cvs_sqft_reported"), M("cvs_common_sqft"), M("cvs_missing_sqft"),
                   M("cvs_stores"), (" %s more square feet than PLUTO's whole building, so the share is capped at "
                                     "100%%." % plural(len(over), "Tier B store reports", "Tier B stores report"))
                   if over else ""))
    out.append("- **Owner names** are shown with runs of spaces collapsed and trailing commas dropped; PLUTO's "
               "exact string is kept in `pluto_lots.ownername_raw`. PLUTO was also queried for the %s lots that "
               "rejected fallbacks pointed at (%s BBLs queried, %s lots returned) so each rejection can be audited; "
               "those lots never enter the rankings.\n" % (M("pluto_audit_lots"), M("pluto_queried"), M("pluto_matched")))
    # --- provenance
    out.append("## Tools, APIs & data provenance\n")
    prov = [[d["name"], d.get("endpoint") or "reference only", d.get("docs") or d.get("catalog") or "",
             d.get("catalog_notes", "")] for d in sig["data_sources"]]
    out.append(md_table(["Dataset", "Endpoint", "Docs / catalog", "Notes"], prov))
    out.append("\n- **Latest Starbucks inspection in the pull:** %s. DOHMH keeps only restaurants in active status, "
               "which is why it works as an open-store universe." % M("dohmh_latest_inspection"))
    out.append("- **HTTP policy:** %s s between calls, exponential backoff on 429/5xx, hard cap of %s calls per run. "
               "Every request is in the `http_log` table; every live response is saved in `data/raw/` with its "
               "SHA-256." % (DELAY_S, MAX_CALLS))
    out.append("- **Schema pre-flight:** field names are read from the live response headers before any query is "
               "built; see `logs/preflight_schema_%s.json` (PLUTO's ZIP field is `zipcode`, and its `bbl` is "
               "number-typed)." % ("live" if not mock else "mock"))
    out.append("- **Libraries:** Python %s, duckdb %s, pandas %s, requests; no LLM APIs and no API keys.\n" % (
        m["_py"], m["_duckdb"], m["_pandas"]))
    # --- corporate context
    out.append("## Corporate context (Layer 1, verified against the cited pages)\n")
    for ch in ("SBUX", "CVS"):
        out.append("**%s**\n" % sig["chains"][ch]["name"])
        for s in sig["chains"][ch]["signals"]:
            refs = " ".join("[%d]" % bibn(u) for u in s["sources"])
            out.append("- %s, %s: %s %s" % (s["date"], s["event"], " ".join(s["facts"]), refs))
        out.append("")
    out.append("Cited Manhattan closures (The Sun Papers [%d]): %s.\n" % (
        bibn(sig["chains"]["SBUX"]["closed_list_source"]),
        "; ".join(c["as_printed"] for c in sig["chains"]["SBUX"]["closed_manhattan_sept_2026"])))
    # --- gaps / pushback
    out.append("## Known gaps & broker pushback prep\n")
    qa = [
        ("\"When do these leases expire?\"", "I don't know, and nothing public tells us; this screen ranks exposure, "
         "not timing, so the first call to each owner is to learn the term."),
        ("\"What about stores that closed after October?\"", "Tier A covers only the cited Sept 2026 wave, and DOHMH "
         "drops closed restaurants on its own schedule, so a later closure can still look open here."),
        ("\"Who is actually behind these LLCs?\"", "PLUTO shows the deed owner, and single-purpose LLCs hide the "
         "beneficial owner; ACRIS deed signatories and NYS DOS filings are the next step."),
        ("\"Is that the store's share or the building's?\"", "For CVS it is the store's licensed square footage; for "
         "Starbucks it is the building's retail share from PLUTO, which is what the spec asked for and is labeled "
         "on every row."),
    ]
    if fragile:
        qa.append(("\"Why is that lot your number one?\"", "Because PLUTO gives it no retail area, so the specified "
                   "fallback counts all of its commercial space; with a %s sf proxy %s, while %s of the %s stay in "
                   "the top %s." % (fi(SBUX_PROXY_SF), "; ".join(fragile), M("sens_top10_kept"), M("tier_b_rows"),
                                     M("tier_b_rows"))))
    qa += [
        ("\"Why drop condos?\"", "In a condo the retail unit is its own tax lot with its own owner, so the building's "
         "billing lot would point you at the wrong person."),
        ("\"Why drop towers, REITs, institutions and tax-exempt owners?\"", "One coffee bar or drugstore is a "
         "rounding error in their income, and they rarely sell on anchor news."),
        ("\"Isn't CVS opening stores again?\"", "Yes, CVS plans about 60 openings in 2026 [%d]; the risk here is the "
         "pharmacy chain's footprint under a standalone balance sheet after the split, not a confirmed closure "
         "list." % bibn(sig["chains"]["CVS"]["signals"][2]["sources"][0])),
        ("\"Seven closures is a tiny sample.\"", "Agreed, which is why the sanity check reports a permutation "
         "p-value instead of a headline, and this one is not significant."
         if not signif else "Agreed, which is why the sanity check reports a permutation p-value."),
        ("\"Starbucks licensed counters?\"", "DOHMH includes licensed stores in hotels, stores and campuses, where "
         "the landlord's lease is with the host, not Starbucks."),
        ("\"Straight-line distance?\"", "Yes, Haversine miles, not walking time, so an avenue block and a street "
         "block count the same."),
    ]
    for q_, a_ in qa:
        out.append("- **%s** %s" % (q_, a_))
    out.append("")
    # --- open questions
    out.append("## Open questions\n")
    if mock:
        out.append("- **Live data not yet pulled in this file.** Run `./run_live.sh`; if any endpoint errors, the "
                   "exact error lands in `pipeline_runs` and `http_log`.")
    out.append("- **Cloud environment:** the first build session ran on the Default environment, which blocks the "
               "NYC/NY hosts; the project now uses \"Real-Estate Sourcing: Franchise Vertical\", which allows them. "
               "`./run_live.sh` re-pulls everything from a laptop in one command.")
    out.append("- **Web research:** search and page fetches worked, so every corporate fact above has a URL; one "
               "candidate source (qncnews.com) refused automated fetches and is not cited.")
    out.append("- **Closures in DOHMH:** %s of the %s cited closures still matched a DOHMH record; matches are "
               "listed in the `closure_matches` table and removed from the open universe." % (
                   M("closures_in_dohmh"), M("closures_cited")))
    out.append("- **Not verified on site:** whether any Tier A space has been re-let, and whether each Tier B store "
               "is still trading today beyond its DOHMH or NYS record.\n")
    # --- loom
    out.append("## 60-second Loom walkthrough (open `report.html` in Chrome)\n")
    out.append("- **Step one, Pipeline Health (about 15 s):** \"Every stage is logged with row counts, match rates "
               "and timings, and condos, towers and institutions are stripped out before anything is ranked.\"")
    out.append("- **Step two, Tier A then Tier B (about 30 s):** \"These are the private landlords whose Starbucks "
               "went dark in September, and these are the owners with the most to lose if Starbucks or CVS "
               "leaves next.\" Read one risk brief aloud.")
    out.append("- **Step three, Caveats (about 15 s):** \"I don't have lease expirations, the closure data does not "
               "prove cannibalization yet, and the Starbucks shares are building-level; this is a one-to-many "
               "origination screen, not a valuation.\"\n")
    # --- bibliography
    out.append("## Bibliography\n")
    for i, u in enumerate(m["_bib"], 1):
        out.append("%d. %s" % (i, u))
    out.append("\n## verify.py output (exact)\n")
    out.append(VERIFY_START)
    out.append("```\n(run `python3 verify.py --paste-into-brief`)\n```")
    out.append(VERIFY_END + "\n")
    return "\n".join(out)


# ---------------------------------------------------------------------------------------------- html
CSS = """
:root{--surface:#ffffff;--surface-2:#f6f6f4;--ink:#191919;--ink-2:#666666;--rule:#e4e4e0;--series-1:#257de0;--series-2:#f47230;--warn-bg:#fff1ec;--warn-ink:#9a2f00;--ok-bg:#eef6ff}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--surface:#191919;--surface-2:#222222;--ink:#efefef;--ink-2:#9c9c9c;--rule:#333333;--series-1:#338ced;--series-2:#e76624;--warn-bg:#3a1d10;--warn-ink:#ffb08a;--ok-bg:#16263a}}
:root[data-theme=dark]{--surface:#191919;--surface-2:#222222;--ink:#efefef;--ink-2:#9c9c9c;--rule:#333333;--series-1:#338ced;--series-2:#e76624;--warn-bg:#3a1d10;--warn-ink:#ffb08a;--ok-bg:#16263a}
*{box-sizing:border-box}body{margin:0;background:var(--surface);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,Helvetica,Arial,sans-serif}
main{max-width:1180px;margin:0 auto;padding:28px 24px 64px}h1{font-size:26px;margin:0 0 4px;letter-spacing:-.01em}
h2{font-size:19px;margin:36px 0 10px;padding-top:12px;border-top:1px solid var(--rule)}.sub{color:var(--ink-2);margin:0 0 18px}
.banner{padding:14px 16px;border-radius:8px;margin:14px 0 6px;font-weight:600}.banner.mock{background:var(--warn-bg);color:var(--warn-ink);border:2px solid var(--series-2)}
.banner.live{background:var(--ok-bg);border:1px solid var(--series-1)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:16px 0}
.kpi{background:var(--surface-2);border-radius:8px;padding:10px 12px}.kpi b{display:block;font-size:22px}.kpi span{color:var(--ink-2);font-size:12.5px}
.tw{overflow-x:auto;border:1px solid var(--rule);border-radius:8px}table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:7px 9px;text-align:left;vertical-align:top;border-bottom:1px solid var(--rule)}th{position:sticky;top:0;background:var(--surface-2);cursor:pointer;white-space:nowrap;user-select:none}
th:after{content:" ↕";color:var(--ink-2);font-size:11px}td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
tr.has-sub td{border-bottom:0;padding-bottom:3px}tr.sub td{color:var(--ink-2);font-size:12.5px;padding-top:0;padding-bottom:12px}tr.sub b{color:var(--ink);font-weight:600}tr:last-child td{border-bottom:0}.muted{color:var(--ink-2)}.note{color:var(--ink-2);font-size:13px;margin:8px 0 0}
.status-ok{color:var(--ink)}.status-bad{color:var(--warn-ink);font-weight:600}code{background:var(--surface-2);padding:1px 4px;border-radius:4px}
ol.bib{font-size:13px;color:var(--ink-2)}ol.bib a{color:var(--ink)}svg text{fill:var(--ink-2);font-size:12px}svg .lbl{fill:var(--ink)}
"""
JS = """
document.querySelectorAll('table.sortable').forEach(t=>{t.querySelectorAll('th').forEach((th,i)=>{th.addEventListener('click',()=>{
const tb=t.tBodies[0],rs=[...tb.rows].filter(r=>!r.classList.contains('sub')),d=th.dataset.d=th.dataset.d==='a'?'d':'a';
const kids=new Map(rs.map(r=>{const k=[];let n=r.nextElementSibling;while(n&&n.classList.contains('sub')){k.push(n);n=n.nextElementSibling}return [r,k]}));
rs.sort((x,y)=>{const a=x.cells[i].dataset.v??x.cells[i].innerText,b=y.cells[i].dataset.v??y.cells[i].innerText;
const na=parseFloat(a),nb=parseFloat(b);const c=(!isNaN(na)&&!isNaN(nb))?na-nb:String(a).localeCompare(String(b));return d==='a'?c:-c});
rs.forEach(r=>{tb.appendChild(r);kids.get(r).forEach(k=>tb.appendChild(k))})})})});
"""


def h(x):
    return html.escape("" if x is None else str(x))


def html_table(cols, data, tid):
    """cols: list of (header, key, kind) where kind in s|i|d|p|1|status|subrow. A 'subrow' column is rendered as a
    full-width line under its row (used for risk briefs) and moves with that row when the table is sorted."""
    main = [c for c in cols if c[2] != "subrow"]
    subs = [c for c in cols if c[2] == "subrow"]
    th = "".join("<th>%s</th>" % h(c[0]) for c in main)
    body = []
    for r in data:
        tds = []
        for _, k, kind in main:
            v = r.get(k)
            if kind in ("i", "d", "p", "1"):
                disp = {"i": fi, "d": fd, "p": fp, "1": fp}[kind](v) + ("%" if kind == "p" and v is not None else "")
                tds.append('<td class="n" data-v="%s">%s</td>' % ("" if v is None else v, h(disp)))
            elif kind == "status":
                tds.append('<td class="%s">%s</td>' % ("status-ok" if v in ("ok", "partial") else "status-bad", h(v)))
            else:
                tds.append("<td>%s</td>" % h(v))
        body.append('<tr%s>%s</tr>' % (' class="has-sub"' if subs else "", "".join(tds)))
        for head, k, _ in subs:
            body.append('<tr class="sub"><td colspan="%d"><b>%s:</b> %s</td></tr>' % (len(main), h(head), h(r.get(k))))
    return '<div class="tw"><table class="sortable" id="%s"><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
        tid, th, "".join(body))


def strip_plot(points, sc):
    """Dot strip: nearest-sibling miles for closed vs open Starbucks (pre-closure network)."""
    if not points:
        return ""
    W, H, L, R, T = 900, 205, 190, 30, 20
    xmax = max(0.5, min(1.5, max(p["mi"] for p in points) * 1.05))
    X = lambda v: L + (min(v, xmax) / xmax) * (W - L - R)
    rows_y = {"closed_sept_2026": 60, "open": 125}
    parts = ['<svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="Nearest-sibling distance, closed vs open Starbucks">' % (W, H)]
    for i in range(0, int(xmax / 0.1) + 1):
        v = i * 0.1
        parts.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="var(--rule)" stroke-width="1"/>' % (X(v), X(v), T, H - 44))
        parts.append('<text x="%.1f" y="%d" text-anchor="middle">%.1f</text>' % (X(v), H - 26, v))
    parts.append('<text x="%d" y="%d" text-anchor="middle">miles to nearest other Manhattan Starbucks (pre-closure network)</text>' % ((L + W - R) // 2, H - 3))
    rx = X(SIBLING_RADIUS_MI)
    parts.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="var(--ink-2)" stroke-width="1.5" stroke-dasharray="6 4"/>' % (rx, rx, T, H - 44))
    parts.append('<text x="%.1f" y="%d">%s mi overlap radius</text>' % (rx + 4, T + 8, SIBLING_RADIUS_MI))
    labels = {"closed_sept_2026": ("Closed Sept 2026", "var(--series-2)", sc.get("n_closed"), sc.get("median_closed_mi")),
              "open": ("Open", "var(--series-1)", sc.get("n_open"), sc.get("median_open_mi"))}
    for status, y in rows_y.items():
        name, col, n, med = labels[status]
        parts.append('<text class="lbl" x="8" y="%d" font-weight="600">%s (n=%s)</text>' % (y + 4, name, n))
        pts = [p for p in points if p["status"] == status]
        for j, p in enumerate(sorted(pts, key=lambda q: q["mi"])):
            jy = y + ((j * 7919) % 21 - 10) if status == "open" else y
            parts.append('<circle cx="%.1f" cy="%d" r="4.5" fill="%s" stroke="var(--surface)" stroke-width="2"><title>%s: %.3f mi</title></circle>' % (
                X(p["mi"]), jy, col, h(p["label"]), p["mi"]))
        if med is not None:
            parts.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="var(--ink)" stroke-width="2"/>' % (X(med), X(med), y - 16, y + 16))
            parts.append('<text class="lbl" x="%.1f" y="%d" text-anchor="middle">median %.3f</text>' % (X(med), y - 20, med))
    parts.append("</svg>")
    return "".join(parts)


def build_report(con, m, sig, tier_a, tier_a_x, tier_b, runs, sc, exc, pts, raw_fetch, geo_x):
    M = lambda k: m[k]["display"]
    mock = M("mode") == "mock"
    banner = ('<div class="banner mock">⚠️ MOCK_OFFLINE: NOT REAL DATA. Owners, BBLs, square footage, distances and '
              'scores below are synthetic fixtures (owners are named MOCK_OFFLINE…). The build container could not '
              'reach the NYC/NY APIs. Run ./run_live.sh to rebuild from live data. Corporate context and citations '
              'are real.</div>' if mock else
              '<div class="banner live">Live public data: NYC Open Data, data.ny.gov and NYC GeoSearch (%s). '
              'Run %s in %s mode: %s HTTP calls, %s responses replayed from data/raw with SHA-256 checks.</div>' % (
                  h(raw_fetch), h(M("run_id")), h(M("mode")), h(M("http_calls")), h(M("cache_hits"))))
    k = lambda v, label: '<div class="kpi"><b>%s</b><span>%s</span></div>' % (h(v), h(label))
    kpis = "".join([k(M("sbux_open"), "open Starbucks (DOHMH)"), k(M("cvs_stores"), "CVS (NYS licenses)"),
                    k("%s / %s" % (M("sbux_bbls"), M("cvs_bbls")), "unique BBLs: Starbucks / CVS"),
                    k(M("condo_lots"), "condo lots excluded"), k(M("inst_lots"), "institutional / tower lots excluded"),
                    k(M("tier_a_rows"), "Tier A dark-space leads"), k(M("http_calls"), "HTTP calls this run")])
    runs_cols = [("Stage", "stage", "s"), ("Status", "status", "status"), ("Records in", "records_in", "i"),
                 ("Records out", "records_out", "i"), ("Match rate", "match_rate_pct", "p"),
                 ("Null rate", "null_rate_pct", "p"), ("Duration (ms)", "duration_ms", "i"), ("Notes", "notes", "s")]
    a_cols = [("Closed store (as reported)", "closed_store_address", "s"), ("BBL", "bbl", "s"),
              ("Owner (PLUTO)", "ownername", "s"), ("Class", "bldgclass", "s"), ("Bldg sq ft", "bldgarea", "i"),
              ("Exposure basis", "exposure_basis", "s"), ("Share of bldg", "concentration_pct", "p"),
              ("Sibling before closure (mi)", "nearest_sibling_mi_preclosure", "d"), ("Score", "exposure_score", "1"),
              ("Risk brief", "risk_brief", "subrow")]
    ax_cols = [("Closed store (as reported)", "as_printed", "s"), ("BBL", "bbl", "s"), ("Owner (PLUTO)", "ownername", "s"),
               ("Reason excluded", "reason", "s")]
    b_cols = [("Rank", "rank", "i"), ("Chain", "chain_name", "s"), ("Store address (lot address)", "addr", "s"),
              ("BBL", "bbl", "s"), ("Owner (PLUTO)", "ownername", "s"), ("Bldg sq ft", "bldgarea", "i"),
              ("Exposure basis", "exposure_basis", "s"), ("Share of bldg", "concentration_pct", "p"),
              ("Nearest sibling (mi)", "nearest_sibling_mi", "d"), ("Score", "exposure_score", "1"),
              ("Risk brief", "risk_brief", "subrow")]
    b2_cols = [("Rank", "rank", "i"), ("Owner (PLUTO)", "ownername", "s"), ("Class", "bldgclass", "s"),
               ("Basis level", "basis_level", "s"), ("Concentration pts", "pts_concentration", "1"),
               ("Cannibalization pts", "pts_cannibalization", "1"), ("Fit pts", "pts_building_fit", "1"),
               ("Score", "exposure_score", "1"),
               ("Rank if comarea → %s sf proxy" % fi(SBUX_PROXY_SF), "rank_if_comarea_replaced_by_proxy", "i")]
    for r in tier_b:
        r["chain_name"] = CHAIN[r["chain"]]
        r["addr"] = store_at(r)
    geo_cols = [("Chain", "chain_name", "s"), ("Store", "store_id", "s"), ("Query sent", "query_short", "s"),
                ("GeoSearch returned", "returned", "s"), ("Match type", "match_type", "s"), ("Reason", "reason", "s"),
                ("Handling", "handling", "s")]
    for x in geo_x:
        x["chain_name"] = "Starbucks (closed)" if x["chain"] == "SBUX_CLOSED" else CHAIN.get(x["chain"], x["chain"])
        x["query_short"] = x["query_text"].replace(", Manhattan, NY", "")
        x["returned"] = (x["label"] or "no match").split(",")[0] + (
            " (%s)" % x["borough"] if x.get("borough") and x["borough"] != "Manhattan" else "")
    sc_rows = [{"g": "Closed Sept 2026 (cited)", "n": sc.get("n_closed"), "med": sc.get("median_closed_mi"),
                "mean": sc.get("mean_closed_mi"), "share": sc.get("pct_closed_within_quarter_mile")},
               {"g": "Open Manhattan Starbucks", "n": sc.get("n_open"), "med": sc.get("median_open_mi"),
                "mean": sc.get("mean_open_mi"), "share": sc.get("pct_open_within_quarter_mile")}]
    sc_cols = [("Group", "g", "s"), ("Stores", "n", "i"), ("Median nearest sibling (mi)", "med", "d"),
               ("Mean (mi)", "mean", "d"), ("Share within %s mi" % SIBLING_RADIUS_MI, "share", "p")]
    exc_cols = [("Bucket", "bucket", "s"), ("Reason", "reason", "s"), ("Lots", "lots", "i"), ("Store rows", "stores", "i")]
    bib = "".join('<li><a href="%s">%s</a></li>' % (h(u), h(u)) for u in m["_bib"])
    signals = []
    for ch in ("SBUX", "CVS"):
        items = "".join("<li><b>%s</b> · %s. %s %s</li>" % (
            h(s["date"]), h(s["event"]), h(" ".join(s["facts"])),
            " ".join('<a href="%s">[%d]</a>' % (h(u), m["_bib"].index(u) + 1) for u in s["sources"]))
            for s in sig["chains"][ch]["signals"])
        signals.append("<h3>%s</h3><ul>%s</ul>" % (h(sig["chains"][ch]["name"]), items))
    caveats = ("<ul><li>Lease expirations are not public; this ranks exposure, not timing.</li>"
               "<li>Tier A covers only the cited Sept 2026 wave; DOHMH drops closed restaurants on its own schedule.</li>"
               "<li>PLUTO shows the deed owner; single-purpose LLCs mask beneficial owners.</li>"
               "<li>CVS shares use the store's NYS licensed area; Starbucks shares use the building's PLUTO retail "
               "area (or commercial area when retail is 0), so they describe the building, not the store. %s of %s "
               "Tier B rows stay in the top %s if the commercial-area step is swapped for the %s sf proxy.</li>"
               "<li>GeoSearch fallback matches count only when house number and street match; rejected lookups are "
               "listed in section 5.</li>"
               "<li>Distances are straight-line (Haversine), not walking time.</li>"
               "<li>With seven closures, the sanity check is a signal, not proof (permutation p = %s).</li></ul>" % (
                   h(M("sens_top10_kept")), h(M("tier_b_rows")), h(M("tier_b_rows")), h(fi(SBUX_PROXY_SF)),
                   h(M("sc_p_value"))))
    verdict = h(sc.get("verdict", "not computed"))
    pv = sc.get("permutation_p_one_sided")
    doc = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Retail Anchor Distress Radar · Manhattan</title>
<meta name="claude:search" content="A Manhattan retail anchor distress screen that maps Starbucks and CVS stores to tax lots and their PLUTO owners. It shows pipeline health logs, two sortable landlord lead tables with two-sentence risk briefs, a nearest-store distance chart and an audit of excluded lots. A white data report with blue and orange accents, like a lead list or due-diligence dashboard.">
<style>%s</style></head><body><main>
<h1>Retail Anchor Distress Radar · Manhattan</h1>
<p class="sub">Starbucks + CVS footprints mapped to tax lots (BBL), joined to PLUTO, filtered to private mid-market owners. Run %s · generated %s UTC.</p>
%s<div class="kpis">%s</div>
<h2>1 · Pipeline health</h2>%s<p class="note">Every stage is wrapped by the logger in pipeline.py and stored in the pipeline_runs table of radar.duckdb. Click any header to sort.</p>
<h2>2 · Tier A: Starbucks closed Sept 2026, private landlords</h2>%s<p class="note">Excluded from Tier A:</p>%s
<h2>3 · Tier B: top exposed open-store landlords</h2>%s
<p class="note">score = 100 × (%s·concentration + %s·cannibalization + %s·building fit). One row per lot, one lot per owner; closed-store lots excluded. CVS shares use the store's NYS licensed area; Starbucks shares are the building's PLUTO retail (or commercial) area.</p>
<p class="note">Score breakdown and sensitivity: the last column re-ranks with the commercial-area fallback replaced by the %s sf proxy (%s of %s stay in the top %s).</p>%s
<h2>4 · Empirical sanity check</h2><p><b>%s.</b> One-sided permutation p = %s (%s draws, seed %s).</p>%s%s
<h2>5 · What was filtered out</h2>%s<p class="note">GeoSearch lookups not used (no lot accepted):</p>%s
<h2>6 · Caveats</h2>%s
<h2>7 · Corporate context (verified)</h2>%s
<h2>Sources</h2><ol class="bib">%s</ol>
</main><script>%s</script></body></html>""" % (
        CSS, h(M("run_id")), h(M("finished_utc")), banner, kpis,
        html_table(runs_cols, runs, "runs"), html_table(a_cols, tier_a, "tiera"), html_table(ax_cols, tier_a_x, "tierax"),
        html_table(b_cols, tier_b, "tierb"), W_CONCENTRATION, W_CANNIBALIZATION, W_FIT,
        h(fi(SBUX_PROXY_SF)), h(M("sens_top10_kept")), h(M("tier_b_rows")), h(M("tier_b_rows")),
        html_table(b2_cols, tier_b, "tierb2"),
        verdict, "%.3f" % pv if pv is not None else "n/a", fi(PERMUTATION_DRAWS), PERMUTATION_SEED,
        strip_plot(pts, sc), html_table(sc_cols, sc_rows, "sanity"), html_table(exc_cols, exc, "excl"),
        html_table(geo_cols, geo_x, "geox"),
        caveats, "".join(signals), bib, JS)
    return doc


# ---------------------------------------------------------------------------------------------- main
def main(db_path=os.path.join(HERE, "radar.duckdb")):
    con = duckdb.connect(db_path)
    sig = json.load(open(os.path.join(HERE, "corporate_signals.json")))
    m = compute_metrics(con)
    meta = rows(con, "SELECT * FROM run_meta")[0]
    m["_py"], m["_duckdb"], m["_pandas"] = meta["python_version"], meta["duckdb_version"], meta["pandas_version"]
    bib = []
    for ch in ("SBUX", "CVS"):
        for s in sig["chains"][ch]["signals"]:
            for u in s["sources"]:
                if u not in bib:
                    bib.append(u)
    for d in sig["data_sources"]:
        for key in ("endpoint", "catalog", "docs"):
            if d.get(key) and d[key] not in bib:
                bib.append(d[key])
    m["_bib"] = bib
    overrides = load_overrides(meta["mode"])
    fixed = [SIBLING_RADIUS_MI, 100, 2026, SBUX_PROXY_SF]
    closure_text = [c["as_printed"] for c in sig["chains"]["SBUX"]["closed_manhattan_sept_2026"]]
    tier_a = rows(con, "SELECT * FROM tier_a ORDER BY exposure_score DESC, bbl")
    for r in tier_a:
        r["risk_brief"], r["brief_source"] = pick_brief(overrides, r, brief_tier_a, fixed + closure_text)
    tier_b = rows(con, "SELECT * FROM tier_b_top10 ORDER BY rank")
    for r in tier_b:
        r["risk_brief"], r["brief_source"] = pick_brief(overrides, r, brief_tier_b, fixed)
    tier_a_x = rows(con, "SELECT * FROM tier_a_excluded ORDER BY store_key")
    runs = rows(con, "SELECT * FROM pipeline_runs ORDER BY seq")
    sc_list = rows(con, "SELECT * FROM sanity_check")
    sc = sc_list[0] if sc_list else {}
    exc = rows(con, """SELECT 'condo' AS bucket, reason, COUNT(DISTINCT bbl) AS lots, COUNT(*) AS stores FROM excluded_condos GROUP BY 2
                       UNION ALL SELECT 'institutional', reason, COUNT(DISTINCT bbl), COUNT(*) FROM excluded_institutional GROUP BY 2
                       ORDER BY 1, 3 DESC, 2""")
    pts = rows(con, """SELECT s.status, n.nn_preclosure_mi AS mi, s.store_address AS label FROM store_locations s
                       JOIN nearest_sibling n USING (chain, store_id) WHERE s.chain = 'SBUX' AND n.nn_preclosure_mi IS NOT NULL""")
    geo_x = rows(con, """
        SELECT g.*, s.coord_source FROM geosearch_exceptions g
        LEFT JOIN store_locations s ON s.chain = CASE WHEN g.chain = 'SBUX_CLOSED' THEN 'SBUX' ELSE g.chain END
                                   AND s.store_id = g.store_id
        ORDER BY CASE g.chain WHEN 'SBUX_CLOSED' THEN 0 WHEN 'SBUX' THEN 1 ELSE 2 END, g.store_id""")
    for x in geo_x:
        cs = x.get("coord_source") or ""
        loc = ("nearby point used for distances only" if cs.startswith("GeoSearch point") else
               "location from %s" % cs if cs else "no location, so left out of distances")
        x["handling"] = "no lot; " + loc
    raw_fetch = "fetch time unknown"
    idx = os.path.join(HERE, "data", "raw", "index.tsv")
    if meta["mode"] != "mock" and os.path.exists(idx):
        ts = sorted(l.split("\t")[0] for l in open(idx) if l.strip())
        raw_fetch = "fetched %s to %s UTC" % (ts[0], ts[-1]) if ts else raw_fetch

    # persist brief inputs for verify.py
    con.execute("CREATE OR REPLACE TABLE brief_metrics (metric VARCHAR, value_display VARCHAR, sql VARCHAR)")
    con.executemany("INSERT INTO brief_metrics VALUES (?, ?, ?)",
                    [(k, v["display"], v["sql"]) for k, v in m.items() if not k.startswith("_")])
    con.execute("CREATE OR REPLACE TABLE risk_briefs (tier VARCHAR, bbl VARCHAR, brief VARCHAR, source VARCHAR)")
    con.executemany("INSERT INTO risk_briefs VALUES (?, ?, ?, ?)",
                    [("A", r["bbl"], r["risk_brief"], r["brief_source"]) for r in tier_a] +
                    [("B", r["bbl"], r["risk_brief"], r["brief_source"]) for r in tier_b])
    con.execute("CREATE OR REPLACE TABLE tier_a_out AS SELECT t.*, b.brief AS risk_brief FROM tier_a t "
                "JOIN risk_briefs b ON b.tier = 'A' AND b.bbl = t.bbl")
    con.execute("CREATE OR REPLACE TABLE tier_b_out AS SELECT t.*, b.brief AS risk_brief FROM tier_b_top10 t "
                "JOIN risk_briefs b ON b.tier = 'B' AND b.bbl = t.bbl")
    mode = meta["mode"]
    src = sig["chains"]["SBUX"]["closed_list_source"]
    con.execute("COPY (SELECT *, '%s' AS data_mode FROM tier_b_out ORDER BY rank) TO '%s' (HEADER, DELIMITER ',')" % (
        mode, os.path.join(HERE, "top_10_landlords.csv")))
    con.execute("COPY (SELECT *, '%s' AS closure_source, '%s' AS data_mode FROM tier_a_out ORDER BY exposure_score DESC, bbl) "
                "TO '%s' (HEADER, DELIMITER ',')" % (src, mode, os.path.join(HERE, "tier_a_closed_landlords.csv")))
    brief = build_brief(con, m, sig, tier_a, tier_a_x, tier_b, runs, sc, exc, raw_fetch, geo_x)
    old = os.path.join(HERE, "MORNING_BRIEF.md")
    with open(old, "w") as f:
        f.write(brief)
    with open(os.path.join(HERE, "report.html"), "w") as f:
        f.write(build_report(con, m, sig, tier_a, tier_a_x, tier_b, runs, sc, exc, pts, raw_fetch, geo_x))
    con.close()
    print("wrote MORNING_BRIEF.md, report.html, top_10_landlords.csv, tier_a_closed_landlords.csv (mode=%s)" % mode)


if __name__ == "__main__":
    main()
