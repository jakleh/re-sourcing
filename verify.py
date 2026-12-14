"""Verification gate. Exits non-zero if any assertion fails.

    python3 verify.py                      # check radar.duckdb, the CSVs and MORNING_BRIEF.md
    python3 verify.py --paste-into-brief   # same, then paste this exact output into MORNING_BRIEF.md

Checks (numbered as in the build spec):
 1  pipeline_runs has a health row for every stage, with timings and match rates
 2  >= 15 unique Manhattan BBLs resolved per chain (and real vs synthetic BBLs never mix)
 3  Tier B has no UNAVAILABLE OWNER, null owner, condo class R*, or bldgarea > 250,000
 4  Tier B has no duplicate BBLs and no overlap with Tier A / closed-store lots
 5  closed-vs-open sibling distance recomputed independently in SQL and printed
 6  every metric, table row, risk-brief number and URL in MORNING_BRIEF.md traces to DuckDB or a cited source
"""
import csv
import json
import os
import re
import sys

import duckdb

import outputs
import pipeline as P

HERE = os.path.dirname(os.path.abspath(__file__))
REQUIRED_STAGES = ["ingest_dohmh", "ingest_nys_cvs", "geosearch_bbl", "pluto_join", "filter_hygiene", "score_and_rank"]
SYNTHETIC = re.compile(r"^109\d{7}$")  # MOCK_OFFLINE fixture blocks 09900-09999 (no such Manhattan blocks)
NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])")
URL = re.compile(r"https?://[^\s)\]>|`\"']+")
# Structural constants a reader sees in the brief, each with where it comes from.
SPEC_CONSTANTS = {
    P.SIBLING_RADIUS_MI: "sibling radius (spec)", P.GEOSEARCH_MIN_CONFIDENCE: "GeoSearch confidence floor (spec)",
    P.MEGA_TOWER_SF: "mega-tower cutoff (spec)", P.SBUX_PROXY_SF: "Starbucks proxy sq ft (spec)",
    P.W_CONCENTRATION: "weight C", P.W_CANNIBALIZATION: "weight K", P.W_FIT: "weight F",
    P.CANNIBALIZATION_CAP: "1/miles cap", P.PERMUTATION_DRAWS: "permutation draws", P.PERMUTATION_SEED: "seed",
    0.2: "HTTP delay seconds (spec)", 150: "HTTP call cap (spec)", 429: "HTTP status", 403: "HTTP status (proxy)",
    256: "SHA-256", 100: "score scale / 100% cap", 1: "cap at 1", 10: "Top 10 (spec)", 15: "Loom step seconds",
    30: "Loom step seconds", 60: "60-second Loom (spec)", 7: "seven cited closures",
    500: "NYS square-footage rounding check (multiples of 500 sf)",
}

lines = []


def say(s=""):
    print(s)
    lines.append(s)


def check(cond, label, detail=""):
    say("[%s] %s%s" % ("PASS" if cond else "FAIL", label, (" :: " + detail) if detail else ""))
    return bool(cond)


def nums(text):
    out = []
    for t in NUM.findall(text):
        t2 = t.replace(",", "")
        try:
            out.append((t, float(t2), len(t2.split(".")[1]) if "." in t2 else 0))
        except ValueError:
            pass
    return out


def allowed_from(values):
    pool = set()
    for v in values:
        if v is None:
            continue
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            if v == v:
                pool.add(float(v))
            continue
        for _, f, _ in nums(str(v)):
            pool.add(f)
    return pool


def covered(tok_val, decimals, pool):
    return any(round(p, decimals) == round(tok_val, decimals) for p in pool)


def main(paste):
    con = duckdb.connect(os.path.join(HERE, "radar.duckdb"), read_only=True)
    q = lambda sql: con.execute(sql).fetchall()
    meta = dict(zip([d[0] for d in con.execute("SELECT * FROM run_meta").description], q("SELECT * FROM run_meta")[0]))
    mode = meta["mode"]
    say("verify.py :: run %s :: mode=%s%s" % (meta["run_id"], mode,
        "  (MOCK_OFFLINE: synthetic fixture, NOT real data)" if mode == "mock" else "  (live public data)"))
    ok = True

    # 1 ------------------------------------------------------------------------------------------
    say("\n# 1 pipeline_runs health")
    runs = q("SELECT stage, status, duration_ms, match_rate_pct, null_rate_pct, records_in, records_out FROM pipeline_runs")
    by = {r[0]: r for r in runs}
    for st in REQUIRED_STAGES + ["preflight", "sanity_check"]:
        r = by.get(st)
        ok &= check(r is not None and r[1] in ("ok", "partial") and r[2] is not None and r[3] is not None and r[4] is not None,
                    "stage %-14s logged" % st,
                    "status=%s duration_ms=%s match=%s%% null=%s%% in=%s out=%s" % r[1:] if r else "missing")

    # 2 ------------------------------------------------------------------------------------------
    say("\n# 2 unique Manhattan BBLs per chain")
    for chain in ("SBUX", "CVS"):
        bbls = [r[0] for r in q("SELECT DISTINCT bbl FROM store_locations WHERE chain = '%s' AND bbl IS NOT NULL" % chain)]
        fmt_ok = all(re.fullmatch(r"1\d{9}", b) for b in bbls)
        syn = sum(1 for b in bbls if SYNTHETIC.match(b))
        if mode == "mock":
            purity = check(syn == len(bbls), "%s BBLs are all synthetic fixture lots (mock run)" % chain, "%d/%d" % (syn, len(bbls)))
        else:
            purity = check(syn == 0, "%s BBLs contain no synthetic fixture lots (live run)" % chain, "%d synthetic" % syn)
        ok &= purity
        ok &= check(len(bbls) >= 15 and fmt_ok, "%s unique 10-digit Manhattan BBLs >= 15" % chain, "%d resolved%s" % (
            len(bbls), " (MOCK_OFFLINE)" if mode == "mock" else ""))

    geo = q("SELECT match_type, query_house, query_street, returned_housenumber, returned_street, confidence, borough "
            "FROM geosearch_results")
    bad_geo = [g for g in geo if not (
        g[5] >= P.GEOSEARCH_MIN_CONFIDENCE and g[6] == "Manhattan" and (
            g[0] == "exact" or (P.norm_house(g[1]) == P.norm_house(g[3]) and P.norm_street(g[2]) == P.norm_street(g[4])
                                and P.norm_house(g[1]) != "")))]
    ok &= check(geo and not bad_geo, "every accepted geocode is exact, or a fallback whose house number and street "
                "equal the query", "%d accepted, %d violations" % (len(geo), len(bad_geo)))

    # 3 ------------------------------------------------------------------------------------------
    say("\n# 3 Tier B hygiene")
    tb = q("SELECT bbl, ownername, bldgclass, bldgarea FROM tier_b_out")
    ok &= check(len(tb) > 0, "Tier B has rows", "%d rows" % len(tb))
    ok &= check(all(o is not None and o.strip() for _, o, _, _ in tb), "zero null owner names")
    ok &= check(all(o.strip().upper() != "UNAVAILABLE OWNER" for _, o, _, _ in tb if o), "zero UNAVAILABLE OWNER")
    ok &= check(all(not (c or "").startswith("R") for _, _, c, _ in tb), "zero condo classes (R*)")
    ok &= check(all(a is not None and a <= P.MEGA_TOWER_SF for _, _, _, a in tb), "zero bldgarea > %s" % "{:,}".format(P.MEGA_TOWER_SF))
    hits = [o for _, o, _, _ in tb if o and any(k in o.upper() for k in P.INSTITUTIONAL_KEYWORDS)]
    ok &= check(not hits, "zero institutional/REIT keyword owners", ", ".join(hits))

    # 4 ------------------------------------------------------------------------------------------
    say("\n# 4 Tier B uniqueness and Tier A/B separation")
    b_bbls = [r[0] for r in tb]
    a_bbls = {r[0] for r in q("SELECT bbl FROM tier_a_out")}
    closed_bbls = {r[0] for r in q("SELECT bbl FROM closed_starbucks WHERE bbl IS NOT NULL")}
    ok &= check(len(b_bbls) == len(set(b_bbls)), "zero duplicate BBLs in Tier B", "%d rows, %d unique" % (len(b_bbls), len(set(b_bbls))))
    owners = [r[0] for r in q("SELECT regexp_replace(upper(ownername), '[^A-Z0-9]+', ' ', 'g') FROM tier_b_out")]
    ok &= check(len(owners) == len(set(owners)), "zero duplicate owners in Tier B")
    ok &= check(not (set(b_bbls) & a_bbls), "zero overlap Tier B vs Tier A", "Tier A rows=%d" % len(a_bbls))
    ok &= check(not (set(b_bbls) & closed_bbls), "zero overlap Tier B vs any cited closure lot")

    # 5 ------------------------------------------------------------------------------------------
    say("\n# 5 sanity check, recomputed independently (Haversine in SQL vs Python in pipeline.py)")
    indep = q("""
        WITH pts AS (SELECT store_id, status, lat, lon FROM store_locations
                     WHERE chain = 'SBUX' AND lat IS NOT NULL AND lon IS NOT NULL),
        d AS (SELECT a.store_id, a.status, min(2 * 3958.7613 * asin(sqrt(
                     pow(sin(radians(b.lat - a.lat) / 2), 2) +
                     cos(radians(a.lat)) * cos(radians(b.lat)) * pow(sin(radians(b.lon - a.lon) / 2), 2)))) AS mi
              FROM pts a JOIN pts b ON a.store_id <> b.store_id GROUP BY 1, 2)
        SELECT d.store_id, d.status, d.mi, n.nn_preclosure_mi FROM d
        JOIN nearest_sibling n ON n.chain = 'SBUX' AND n.store_id = d.store_id""")
    maxdiff = max((abs(a - b) for _, _, a, b in indep), default=0.0)
    ok &= check(len(indep) > 0 and maxdiff < 1e-9, "per-store nearest-sibling distances match", "%d stores, max |diff| = %.2e mi" % (len(indep), maxdiff))
    med = lambda xs: (sorted(xs)[len(xs) // 2] if len(xs) % 2 else sum(sorted(xs)[len(xs) // 2 - 1:len(xs) // 2 + 1]) / 2) if xs else None
    cl = [r[2] for r in indep if r[1] == "closed_sept_2026"]
    op = [r[2] for r in indep if r[1] == "open"]
    sc = dict(zip([d[0] for d in con.execute("SELECT * FROM sanity_check").description], q("SELECT * FROM sanity_check")[0]))
    same = (abs(med(cl) - sc["median_closed_mi"]) < 1e-9 and abs(med(op) - sc["median_open_mi"]) < 1e-9 and
            abs(sum(cl) / len(cl) - sc["mean_closed_mi"]) < 1e-9 and abs(sum(op) / len(op) - sc["mean_open_mi"]) < 1e-9)
    ok &= check(same, "medians/means match the sanity_check table")
    say("    closed Sept 2026: n=%d  median=%.3f mi  mean=%.3f mi" % (len(cl), med(cl), sum(cl) / len(cl)))
    say("    open           : n=%d  median=%.3f mi  mean=%.3f mi" % (len(op), med(op), sum(op) / len(op)))
    say("    verdict        : %s; one-sided permutation p=%.3f" % (sc["verdict"], sc["permutation_p_one_sided"]))

    # 6 ------------------------------------------------------------------------------------------
    say("\n# 6 MORNING_BRIEF.md traceability")
    brief = open(os.path.join(HERE, "MORNING_BRIEF.md")).read()
    body = re.sub(re.escape(outputs.VERIFY_START) + ".*?" + re.escape(outputs.VERIFY_END), "", brief, flags=re.S)
    stale = 0
    for metric, disp, sql in q("SELECT metric, value_display, sql FROM brief_metrics"):
        kind = next(k for n, _, k in outputs.METRICS if n == metric)
        fresh = outputs.fmt(con.execute(sql).fetchall()[0][0], kind)
        stale += fresh != disp
    ok &= check(stale == 0, "every brief_metrics value re-derives from its stored SQL", "%d metrics" % len(q("SELECT 1 FROM brief_metrics")))
    sig = json.load(open(os.path.join(HERE, "corporate_signals.json")))
    cited = set()
    for ch in sig["chains"].values():
        for s in ch["signals"]:
            cited.update(s["sources"])
        if ch.get("closed_list_source"):
            cited.add(ch["closed_list_source"])
    for d in sig["data_sources"]:
        cited.update(d.get(k) for k in ("endpoint", "catalog", "docs") if d.get(k))
    found = {u.rstrip(".,;") for u in URL.findall(body)}
    ok &= check(found and found <= cited, "every URL in the brief is a cited source or a data endpoint",
                "%d URLs; unknown: %s" % (len(found), sorted(found - cited)[:3]))
    ok &= check(cited <= found, "every cited source appears in the brief", "missing: %s" % sorted(cited - found)[:3])

    def table_after(header):
        sec = body.split(header, 1)[1] if header in body else ""
        out, started = [], False
        for ln in sec.splitlines():
            if ln.startswith("|"):
                started = True
                out.append([c.strip() for c in re.split(r"(?<!\\)\|", ln.strip())[1:-1]])
            elif started:
                break
        return out[2:]
    ta = table_after("## Tier A")
    tbm = table_after("## Tier B")
    db_a = {r[0]: r[1:] for r in q("SELECT bbl, ownername, exposure_score, risk_brief FROM tier_a_out")}
    db_b = {r[0]: r[1:] for r in q("SELECT bbl, ownername, exposure_score, risk_brief, rank FROM tier_b_out")}
    a_ok = len(ta) == len(db_a) and all(r[1] in db_a and r[2] == db_a[r[1]][0] and r[8] == "%.1f" % db_a[r[1]][1]
                                        and r[9].replace("\\|", "|") == db_a[r[1]][2] for r in ta)
    b_ok = len(tbm) == len(db_b) and all(r[3] in db_b and r[4] == db_b[r[3]][0] and r[9] == "%.1f" % db_b[r[3]][1]
                                         and r[10].replace("\\|", "|") == db_b[r[3]][2] and r[0] == str(db_b[r[3]][3]) for r in tbm)
    ok &= check(a_ok, "Tier A table rows (BBL, owner, score, brief) equal tier_a_out", "%d rows" % len(ta))
    ok &= check(b_ok, "Tier B table rows (rank, BBL, owner, score, brief) equal tier_b_out", "%d rows" % len(tbm))
    for fname, table, key in (("top_10_landlords.csv", "tier_b_out", "bbl"), ("tier_a_closed_landlords.csv", "tier_a_out", "bbl")):
        with open(os.path.join(HERE, fname)) as fh:
            rows_csv = list(csv.DictReader(fh))
        db_set = {r[0] for r in q("SELECT %s FROM %s" % (key, table))}
        ok &= check({r[key] for r in rows_csv} == db_set and all(r["data_mode"] == mode for r in rows_csv),
                    "%s matches %s" % (fname, table), "%d rows" % len(rows_csv))

    # risk briefs: every number must come from that row's own fields (or a fixed spec constant)
    bad = []
    row_cols = {"A": "SELECT * FROM tier_a_out", "B": "SELECT * FROM tier_b_out"}
    for tier, sql in row_cols.items():
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        for row in cur.fetchall():
            r = dict(zip(cols, row))
            pool = allowed_from([v for k, v in r.items() if k != "risk_brief"]) | {
                P.SIBLING_RADIUS_MI, 100.0, 2026.0, float(P.SBUX_PROXY_SF)}
            if r.get("closure_key"):
                pool |= allowed_from([c["as_printed"] for c in sig["chains"]["SBUX"]["closed_manhattan_sept_2026"]])
            for tok, val, dec in nums(r["risk_brief"]):
                if not covered(val, dec, pool):
                    bad.append("%s/%s:%s" % (tier, r["bbl"], tok))
    ok &= check(not bad, "every number in every risk brief comes from its own row", ", ".join(bad[:5]))

    # every other number in the brief must trace to DuckDB, corporate_signals.json, or a named spec constant
    pool = allowed_from([d for _, d, _ in q("SELECT metric, value_display, sql FROM brief_metrics")])
    for t in ("tier_a_out", "tier_b_out", "tier_a_excluded", "sanity_check", "run_meta", "pipeline_runs",
              "geosearch_exceptions"):
        cur = con.execute("SELECT * FROM %s" % t)
        for row in cur.fetchall():
            pool |= allowed_from(list(row))
    pool |= allowed_from([json.dumps(sig)])
    idx = os.path.join(HERE, "data", "raw", "index.tsv")
    if mode != "mock" and os.path.exists(idx):                     # fetch timestamps quoted in the banner
        pool |= allowed_from([ln.split("\t")[0] for ln in open(idx) if ln.strip()])
    pool |= {float(k) for k in SPEC_CONSTANTS}
    text = re.sub(URL, " ", body)
    text = re.sub(r"^\s*\d+\.\s", " ", text, flags=re.M)          # ordered-list markers in the bibliography
    unexplained = sorted({tok for tok, val, dec in nums(text) if not covered(val, dec, pool)})
    ok &= check(not unexplained, "every number in the brief traces to DuckDB, a cited source, or a named spec constant",
                "%d numeric tokens checked%s" % (len(nums(text)), "; unexplained: " + ", ".join(unexplained[:8]) if unexplained else ""))

    say("\nRESULT: %s" % ("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED"))
    if paste:
        new = re.sub(re.escape(outputs.VERIFY_START) + ".*?" + re.escape(outputs.VERIFY_END),
                     outputs.VERIFY_START + "\n```\n" + "\n".join(lines) + "\n```\n" + outputs.VERIFY_END, brief, flags=re.S)
        with open(os.path.join(HERE, "MORNING_BRIEF.md"), "w") as fh:
            fh.write(new)
        print("(pasted into MORNING_BRIEF.md)")
    con.close()
    return ok


if __name__ == "__main__":
    sys.exit(0 if main("--paste-into-brief" in sys.argv) else 1)
