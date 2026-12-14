"""Verification gate for the calibration module. Exit code 0 only if every check passes.

    python3 verify_calibration.py

Independent of the pipeline code: the statistics, trigger definitions and report formatting are
re-implemented here from PREREGISTRATION.md (nothing is imported from stage*.py or outputs_cal.py), then
compared with calibration.duckdb and with the text of the deliverables. Output has no timestamps, so the
same database always prints the same report.
"""
import csv
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from datetime import date, timedelta

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
Z = 1.959963984540054
PI = 0.02
TOL = 1e-9

# Pre-registered definitions (PREREGISTRATION.md), re-implemented here.
WIN_FAR, WIN_NEAR = 545, 180
PASS_LIFT, WEAK_LIFT, ALPHA, MIN_TRIG = 2.5, 1.5, 0.05, 10
TRIGGERS = {
    "A": ("P_all", lambda f: (f.dob_hazardous_count_win >= 1) | (f.severe_total_win >= 3)),
    "B1": ("P_link", lambda f: f.sibling_distress_win.astype(bool) | f.sibling_deed_win.astype(bool)),
    "B2": ("P_all", lambda f: f.refi_wall.astype(bool) | f.long_hold.astype(bool)),
    "A_AND_B": ("P_link", lambda f: ((f.dob_hazardous_count_win >= 1) | (f.severe_total_win >= 3))
                & (f.sibling_distress_win.astype(bool) | f.sibling_deed_win.astype(bool) | f.refi_wall.astype(bool) | f.long_hold.astype(bool))),
    "A_c1": ("P_all", lambda f: f.ecb_class1_swo_win >= 1),
    "A_sev3": ("P_all", lambda f: f.severe_total_win >= 3),
    "A_hpdc1": ("P_all", lambda f: f.hpd_class_c_win >= 1),
    "B1_distress": ("P_link", lambda f: f.sibling_distress_win.astype(bool)),
    "B1_deed": ("P_link", lambda f: f.sibling_deed_win.astype(bool)),
    "B2_refi": ("P_all", lambda f: f.refi_wall.astype(bool)),
    "B2_refi_mtge": ("P_all", lambda f: f.refi_wall_mtge_only.astype(bool)),
    "B2_hold": ("P_all", lambda f: f.long_hold.astype(bool)),
    "A_AND_B2": ("P_all", lambda f: ((f.dob_hazardous_count_win >= 1) | (f.severe_total_win >= 3))
                 & (f.refi_wall.astype(bool) | f.long_hold.astype(bool))),
}
PRIMARY = ["A", "B1", "B2", "A_AND_B"]
REQUIRED_STAGES = ["acris_sold_cohort", "pluto_control_cohort", "hpd_entity_resolution", "axis_a_distress",
                   "axis_b_sponsor_capital", "calibration_stats", "live_watchlist"]
EXTRA_STAGES = ["holdout_replication", "capture_spotcheck", "crm_handoff"]
FILL_IN = ["crm_property_id", "crm_first_record_date", "date_first_aware", "owner_contacted", "first_owner_contact_date",
           "pitched", "pitch_date", "outcome", "lost_to", "pass_reason", "crm_notes"]

results = []


def check(cid, name, ok, detail):
    results.append((cid, name, bool(ok), detail))


# ---- formatting, mirrored from the report (a change there must be mirrored here) ----
def pct(x):
    return "%.1f%%" % (100 * x)


def x2(x):
    return "%.2f" % x


def p4(p):
    return "<0.0001" if p < 0.0001 else "%.4f" % p


def prob(x):
    return "%.2f%%" % (100 * x)


def stats2x2(a, b, c, d):
    n1, n0 = a + b, c + d
    r1, r0 = a / n1, c / n0
    corr = min(a, b, c, d) == 0
    A, B, C, D = (a + .5, b + .5, c + .5, d + .5) if corr else (a, b, c, d)
    lift = (A / (A + B)) / (C / (C + D))
    se_l = math.sqrt(1 / A - 1 / (A + B) + 1 / C - 1 / (C + D))
    orr = A * D / (B * C)
    se_o = math.sqrt(1 / A + 1 / B + 1 / C + 1 / D)
    p = float(fisher_exact([[a, b], [c, d]], alternative="two-sided")[1])
    return {"a_sold_trig": a, "b_sold_not": b, "c_unsold_trig": c, "d_unsold_not": d, "n_sold": n1, "n_unsold": n0,
            "n_triggered": a + c, "sold_rate": r1, "unsold_rate": r0, "lift": lift,
            "lift_ci_lo": math.exp(math.log(lift) - Z * se_l), "lift_ci_hi": math.exp(math.log(lift) + Z * se_l),
            "odds_ratio": orr, "or_ci_lo": math.exp(math.log(orr) - Z * se_o), "or_ci_hi": math.exp(math.log(orr) + Z * se_o),
            "fisher_p": p, "p_sale_given_trigger": r1 * PI / (r1 * PI + r0 * (1 - PI)),
            "p_sale_given_no_trigger": (1 - r1) * PI / ((1 - r1) * PI + (1 - r0) * (1 - PI))}


def verdict(s):
    if s["lift"] < WEAK_LIFT:
        return "FAIL (KILL)"
    if s["lift"] >= PASS_LIFT and s["fisher_p"] < ALPHA and s["n_triggered"] >= MIN_TRIG:
        return "PASS"
    return "WEAK / MIXED"


def close(x, y):
    return abs(float(x) - float(y)) <= TOL * max(1.0, abs(float(y)))


def D(x):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    if isinstance(x, pd.Timestamp):
        return x.date()
    if isinstance(x, str):
        return date.fromisoformat(x[:10])
    return x


def main():
    con = duckdb.connect(os.path.join(HERE, "calibration.duckdb"), read_only=True)
    brief = open(os.path.join(HERE, "CALIBRATION_BRIEF.md"), encoding="utf-8").read()
    # the pasted output of this script is not evidence for itself: check the brief without it
    brief = re.sub(r"<!-- VERIFY_OUTPUT_START -->.*?<!-- VERIFY_OUTPUT_END -->", "", brief, flags=re.S)
    crm_md = open(os.path.join(HERE, "CRM_HANDOFF.md"), encoding="utf-8").read()
    report = open(os.path.join(HERE, "calibration_report.html"), encoding="utf-8").read()
    prereg = open(os.path.join(HERE, "PREREGISTRATION.md"), encoding="utf-8").read()

    # ================================================================ 1. anti-lookahead
    ev = con.execute("SELECT * FROM feature_events").df()
    for col in ("t0", "win_lo", "win_hi", "signal_date"):
        ev[col] = pd.to_datetime(ev[col]).dt.date
    bad_win = int(((ev.win_hi != ev.t0 - timedelta(days=WIN_NEAR)) | (ev.win_lo != ev.t0 - timedelta(days=WIN_FAR))).sum())
    late = int((ev.signal_date > ev.win_hi).sum())
    inwin = ev[ev.axis.isin(["A", "B1"])]
    early = int((inwin.signal_date < inwin.win_lo).sum())
    check("1.1", "anti-lookahead: feature records dated after T0-180d", late == 0 and bad_win == 0,
          "%d of %s feature_events rows (SOLD, UNSOLD, SOLD_HOLDOUT, UNSOLD_HOLDOUT) are dated after T0-180d; %d rows carry a "
          "window other than [T0-545d, T0-180d]" % (late, "{:,}".format(len(ev)), bad_win))
    check("1.2", "anti-lookahead: Axis A / B1 records inside the window", early == 0,
          "%d of %s Axis A and B1 evidence rows are dated before T0-545d" % (early, "{:,}".format(len(inwin))))
    nb = 0
    for t in ("features", "holdout_features"):
        f = con.execute("SELECT t0, obs_date, last_financing_date, last_deed_date FROM %s" % t).df()
        for col in f.columns:
            f[col] = pd.to_datetime(f[col]).dt.date
        nb += int((f.obs_date != f.t0 - timedelta(days=WIN_NEAR)).sum())
        nb += int((f.last_financing_date.notna() & (f.last_financing_date > f.obs_date)).sum())
        nb += int((f.last_deed_date.notna() & (f.last_deed_date > f.obs_date)).sum())
    check("1.3", "anti-lookahead: Axis B2 history ends at T0-180d", nb == 0,
          "%d buildings with an observation date other than T0-180d or a deed / financing record after it" % nb)
    crm = pd.read_csv(os.path.join(HERE, "crm_handoff.csv"), dtype=str, keep_default_na=False)
    h = crm[crm.row_type == "historical_sale"]
    nbad = 0
    for _, r in h.iterrows():
        sd = D(r.sale_date)
        lo, hi = sd - timedelta(days=WIN_FAR), sd - timedelta(days=WIN_NEAR)
        if D(r.signal_window_start) != lo or D(r.signal_window_end) != hi:
            nbad += 1
            continue
        ds = [D(x) for x in re.findall(r"(?:^|; )(\d{4}-\d{2}-\d{2}) ", r.signal_evidence)]
        for x in [D(r.signal_date) if r.signal_date else None, D(r.first_filing_in_window) if r.first_filing_in_window else None,
                  D(r.last_filing_in_window) if r.last_filing_in_window else None] + ds:
            if x is not None and not (lo <= x <= hi):
                nbad += 1
                break
    check("1.4", "anti-lookahead: CRM handoff signal dates", nbad == 0,
          "%d of %d historical rows have a window other than [sale-545d, sale-180d] or a signal / evidence date outside it"
          % (nbad, len(h)))
    consts = {"WIN_FAR": 545, "WIN_NEAR": 180, "BASE_RATE": 0.02, "MEGA_CLUSTER": 50, "REFI_LO": 4, "REFI_HI": 10,
              "HOLD_LONG_YEARS": 15, "ARMS_LENGTH_MIN": 1_000_000}
    sys.path.insert(0, HERE)
    import common  # constants only
    s4 = open(os.path.join(HERE, "stage4_stats.py")).read()
    miss = [k for k in consts if not hasattr(common, k)]
    vals = {k: float(getattr(common, k)) for k in consts if hasattr(common, k)}
    thr = re.search(r"PASS_LIFT, WEAK_LIFT, ALPHA, MIN_TRIGGERED = ([\d.]+), ([\d.]+), ([\d.]+), (\d+)", s4)
    pre_ok = ("[T0 - 545 days, T0 - 180 days]" in prereg and "lift >= 2.5 AND Fisher p < 0.05 AND at least 10 triggered" in prereg
              and "**FAIL (KILL)**: lift < 1.5" in prereg and "base rate `pi = 0.02`" in prereg and "more than 50 buildings" in prereg
              and "`4 <= mtge_age_years <= 10`" in prereg and "15 years before obs" in prereg and "of at least $1M" in prereg)
    ok = (not miss and all(close(vals.get(k, -1), v) for k, v in consts.items()) and thr is not None
          and tuple(float(x) for x in thr.groups()) == (2.5, 1.5, 0.05, 10.0) and pre_ok)
    check("1.5", "pre-registered constants", ok,
          "window 545/180 d, base rate 0.02, mega-cluster > 50, refi 4-10 y, long hold 15 y, $1M deed floor (common.py) and "
          "kill-test thresholds 2.5 / 1.5 / 0.05 / 10 (stage4_stats.py) match PREREGISTRATION.md")
    first = subprocess.run(["git", "log", "--diff-filter=A", "--format=%h", "--", "calibration/PREREGISTRATION.md"],
                           cwd=ROOT, capture_output=True, text=True).stdout.split()
    pre_commit = first[-1] if first else None
    leak = []
    if pre_commit:
        tree = subprocess.run(["git", "ls-tree", "-r", "--name-only", pre_commit, "calibration/"], cwd=ROOT,
                              capture_output=True, text=True).stdout.split()
        leak = [x for x in tree if x.endswith(("stage3_features.py", "stage4_stats.py", "stage4b_replication.py"))]
    check("1.6", "pre-registration committed before features and statistics", bool(pre_commit) and not leak,
          "PREREGISTRATION.md first committed in %s; that commit holds no feature or statistics code" % pre_commit)

    # ================================================================ 2. cohort integrity
    coh = con.execute("SELECT * FROM cohort").df()
    ho = con.execute("SELECT * FROM holdout_cohort").df()
    sold, uns = set(coh[coh.cohort == "SOLD"].bbl), set(coh[coh.cohort == "UNSOLD"].bbl)
    hs, hu = set(ho[ho.cohort == "SOLD_HOLDOUT"].bbl), set(ho[ho.cohort == "UNSOLD_HOLDOUT"].bbl)
    dup = int(coh.bbl.duplicated().sum() + ho.bbl.duplicated().sum())
    over = len(sold & uns) + len(hs & hu) + len((sold | uns) & (hs | hu))
    allc = pd.concat([coh[["bbl", "bldgclass", "bldgarea"]], ho[["bbl", "bldgclass", "bldgarea"]]])
    r_cls = int(allc.bldgclass.fillna("").str.startswith("R").sum())
    big = int((allc.bldgarea.astype(float) > 250_000).sum())
    scope = dict(con.execute("SELECT k, v FROM design_params").fetchall())["scope"].split("/")
    out_scope = int((~allc.bldgclass.fillna("").str[:1].isin(scope)).sum())
    check("2.1", "cohort integrity", dup == 0 and over == 0 and r_cls == 0 and big == 0 and out_scope == 0,
          "%d SOLD / %d UNSOLD primary, %d SOLD / %d UNSOLD held-out: %d overlapping BBLs (within or across samples), "
          "%d duplicates, %d R* (condo) classes, %d over 250,000 sq ft, %d outside scope %s"
          % (len(sold), len(uns), len(hs), len(hu), over, dup, r_cls, big, out_scope, "/".join(scope)))
    pool = con.execute("SELECT * FROM sold_eligible_pool").df()
    pool = pool[pool.prefix.isin(scope)]
    check("2.2", "primary + held-out SOLD = the eligible pool", set(pool.bbl) == (sold | hs) and not (sold & hs),
          "%d eligible C/D/S sales = %d primary + %d held-out" % (len(pool), len(sold), len(hs)))
    m = con.execute("SELECT document_id, doc_type, rec_date, document_amt, percent_trans FROM acris_master_mn").df()
    m["rec_date"] = pd.to_datetime(m["rec_date"]).dt.date
    sd = pool[["bbl", "document_id"]].merge(m, on="document_id", how="left")
    badd = sd[(sd.doc_type != "DEED") | (sd.document_amt < 3_000_000) | (sd.document_amt > 30_000_000)
              | (sd.rec_date < date(2025, 1, 1)) | (sd.rec_date > date(2026, 10, 31))
              | (sd.percent_trans.notna() & ~sd.percent_trans.isin([0, 100]))]
    check("2.3", "SOLD deeds meet the cohort definition", len(badd) == 0,
          "%d of %d SOLD deeds fail DEED / $3M-$30M / recorded 2025-01-01..2026-10-31 / percent_trans 100" % (len(badd), len(sd)))
    nbad = 0
    for lt, cset in (("cohort_legals_full", uns), ("holdout_legals_full", hu)):
        lg = con.execute("SELECT DISTINCT document_id, bbl FROM %s" % lt).df()
        x = lg[lg.bbl.isin(cset)].merge(m, on="document_id")
        nbad += int(((x.doc_type == "DEED") & (x.document_amt >= 1_000_000) & (x.rec_date >= date(2024, 7, 1))
                     & (x.rec_date <= date(2026, 12, 1))).sum())
    check("2.4", "controls had no arm's-length sale", nbad == 0,
          "%d DEEDs of $1M+ recorded 2024-07-01..2026-12-01 in the full ACRIS history of the %d controls" % (nbad, len(uns) + len(hu)))

    # ================================================================ 3. sizes, logging, budget
    check("3.1", "minimum cohort sizes", len(sold) >= 50 and len(uns) >= 75,
          "SOLD %d (>= 50), UNSOLD %d (>= 75)" % (len(sold), len(uns)))
    runs = con.execute("SELECT stage, status, records_in, records_out FROM calibration_runs").df()
    nrun = con.execute("SELECT count(DISTINCT run_id) FROM calibration_runs").fetchone()[0]
    st = dict(zip(runs.stage, runs.status))
    ok = nrun == 1 and all(st.get(s) == "ok" for s in REQUIRED_STAGES + EXTRA_STAGES) and len(runs) == len(set(runs.stage))
    check("3.2", "every stage logged in calibration_runs", ok,
          "1 run; status ok for %s" % ", ".join(s for s in REQUIRED_STAGES + EXTRA_STAGES if st.get(s) == "ok"))
    with open(os.path.join(HERE, "logs", "http_ledger.tsv")) as fh:
        calls = sum(1 for line in fh if line.strip() and not line.startswith("call_no"))
    check("3.3", "HTTP budget", calls <= 300, "%d of 300 requests used (logs/http_ledger.tsv)" % calls)

    # ================================================================ 4. statistics re-derived
    feats = con.execute("SELECT * FROM features").df()
    ev_a = ev[ev.axis == "A"]
    nbad = 0
    for t, cohorts in (("features", ("SOLD", "UNSOLD")), ("holdout_features", ("SOLD_HOLDOUT", "UNSOLD_HOLDOUT"))):
        f = con.execute("SELECT * FROM %s" % t).df()
        e = ev_a[ev_a.cohort.isin(cohorts)]
        cnt = e.groupby(["bbl", "component"])["n"].sum().unstack(fill_value=0)
        for col in ("dob_ecb_count_win", "ecb_class1_swo_win", "dob_haz_viol_win", "hpd_class_c_win"):
            if col not in cnt.columns:
                cnt[col] = 0
        g = f.set_index("bbl").join(cnt, rsuffix="_ev").fillna({c + "_ev": 0 for c in cnt.columns})
        for col in ("dob_ecb_count_win", "ecb_class1_swo_win", "dob_haz_viol_win", "hpd_class_c_win"):
            nbad += int((g[col].astype(int) != g[col + "_ev"].astype(int)).sum())
        haz = g.ecb_class1_swo_win_ev + g.dob_haz_viol_win_ev
        sev = g.dob_ecb_count_win_ev + g.dob_haz_viol_win_ev + g.hpd_class_c_win_ev
        nbad += int(((haz >= 1) | (sev >= 3)).ne(g.signal_A.astype(bool)).sum())
        age = pd.to_numeric(g.mtge_age_years)
        nbad += int(((age >= 4) & (age <= 10)).ne(g.refi_wall.astype(bool)).sum())
        nbad += int((g.refi_wall.astype(bool) | g.long_hold.astype(bool)).ne(g.signal_B2.astype(bool)).sum())
    check("4.1", "signal_A and B2 rebuilt from raw evidence", nbad == 0,
          "%d mismatches when Axis A counts and signal_A are rebuilt from feature_events and B2 from financing age, "
          "over %d primary and %d held-out buildings" % (nbad, len(feats), len(ho)))
    cs = con.execute("SELECT * FROM calibration_stats").df().set_index("trigger_id")
    pops = {"P_all": feats, "P_link": feats[feats.b1_linkage_valid.astype(bool)]}
    mism, rows_missing, mine = [], [], {}
    for tid, (pop, fn) in TRIGGERS.items():
        g = pops[pop]
        trig = fn(g).astype(bool)
        s_ = g.cohort == "SOLD"
        r = stats2x2(int((trig & s_).sum()), int((~trig & s_).sum()), int((trig & ~s_).sum()), int((~trig & ~s_).sum()))
        mine[tid] = r
        db = cs.loc[tid]
        for k, v in r.items():
            if not close(v, db[k]):
                mism.append("%s.%s" % (tid, k))
        if tid in PRIMARY and verdict(r) != db.verdict:
            mism.append("%s.verdict" % tid)
    ps = [mine[t]["fisher_p"] for t in PRIMARY]
    order = sorted(range(4), key=lambda i: ps[i])
    holm, run = {}, 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (4 - rank) * ps[i]))
        holm[PRIMARY[i]] = run
    mism += ["%s.holm_p" % t for t in PRIMARY if not close(holm[t], cs.loc[t, "holm_p"])]
    cuts = dict(con.execute("SELECT k, v FROM design_params_ctrl").fetchall())
    c1, c2 = float(cuts["size_tercile_cut1"]), float(cuts["size_tercile_cut2"])
    fz = feats.merge(coh[["bbl", "bldgarea"]], on="bbl")
    band = np.where(fz.bldgarea <= c1, "S", np.where(fz.bldgarea <= c2, "M", "L"))
    num = den = 0.0
    for b_ in ("S", "M", "L"):
        g = fz[band == b_]
        t_, s_ = TRIGGERS["A"][1](g).astype(bool), g.cohort == "SOLD"
        n = len(g)
        num += int((t_ & s_).sum()) * int((~t_ & ~s_).sum()) / n
        den += int((~t_ & s_).sum()) * int((t_ & ~s_).sum()) / n
    mh = num / den
    if not close(mh, cs.loc["A", "mh_or_size_adjusted"]):
        mism.append("A.mh_or")
    check("4.2", "kill-test statistics recomputed", not mism,
          "%d triggers: 2x2 counts, lift + Katz CI, odds ratio + Woolf CI, Fisher p, Bayes P(sale), verdicts, Holm p and the "
          "Mantel-Haenszel OR all match calibration_stats to 1e-9 relative%s" % (len(TRIGGERS), "" if not mism else "; mismatches: " + ", ".join(mism)))
    hf = con.execute("SELECT * FROM holdout_features").df()
    hf["cohort"] = np.where(hf.cohort == "SOLD_HOLDOUT", "SOLD", "UNSOLD")
    rs = con.execute("SELECT * FROM replication_stats").df().set_index("trigger_id")
    mism2, repl = [], {}
    for tid in rs.index:
        pop, fn = TRIGGERS[tid]
        trig = fn(hf).astype(bool)
        s_ = hf.cohort == "SOLD"
        r = stats2x2(int((trig & s_).sum()), int((~trig & s_).sum()), int((trig & ~s_).sum()), int((~trig & ~s_).sum()))
        repl[tid] = r
        for k, v in r.items():
            if not close(v, rs.loc[tid, k]):
                mism2.append("%s.%s" % (tid, k))
        if verdict(r) != rs.loc[tid, "same_rule_verdict"]:
            mism2.append("%s.verdict" % tid)
    check("4.3", "held-out replication recomputed", not mism2 and all(TRIGGERS[t][0] == "P_all" for t in rs.index),
          "%d triggers on %d held-out SOLD / %d controls match replication_stats to 1e-9 relative%s" % (
              len(rs), int((hf.cohort == "SOLD").sum()), int((hf.cohort == "UNSOLD").sum()), "" if not mism2 else "; " + ", ".join(mism2)))

    def row_md(tid, r, tier):
        lab = cs.loc[tid, "trigger"]
        popn = "all" if TRIGGERS[tid][0] == "P_all" else "linked"
        return "| %s | %s %d / %d | %s (%d/%d) | %s (%d/%d) | %sx [%s, %s] | %s [%s, %s] | %s | %s | %s | **%s** |" % (
            lab, popn, r["n_sold"], r["n_unsold"], pct(r["sold_rate"]), r["a_sold_trig"], r["n_sold"], pct(r["unsold_rate"]),
            r["c_unsold_trig"], r["n_unsold"], x2(r["lift"]), x2(r["lift_ci_lo"]), x2(r["lift_ci_hi"]), x2(r["odds_ratio"]),
            x2(r["or_ci_lo"]), x2(r["or_ci_hi"]), p4(r["fisher_p"]), p4(holm[tid]) if tier == "primary" else "n/a",
            prob(r["p_sale_given_trigger"]), verdict(r) if tier == "primary" else "exploratory (no verdict)")

    missing = [t for t in TRIGGERS if row_md(t, mine[t], "primary" if t in PRIMARY else "secondary") not in brief]
    for tid in rs.index:
        r = repl[tid]
        line = "| %s | %s (%d/%d) | %s (%d/%d) | %sx [%s, %s] | %s | %s | %sx | %s |" % (
            cs.loc[tid, "trigger"], pct(r["sold_rate"]), r["a_sold_trig"], r["n_sold"], pct(r["unsold_rate"]), r["c_unsold_trig"],
            r["n_unsold"], x2(r["lift"]), x2(r["lift_ci_lo"]), x2(r["lift_ci_hi"]), p4(r["fisher_p"]), verdict(r),
            x2(mine[tid]["lift"]), "yes" if (r["lift"] > 1) == (mine[tid]["lift"] > 1) else "no")
        if line not in brief:
            missing.append("replication " + tid)
    a = mine["A"]
    phrases = [
        "Example, Axis A: %.4f x 0.02 / (%.4f x 0.02 + %.4f x 0.98) = %s, versus %s for an untriggered building." % (
            a["sold_rate"], a["sold_rate"], a["unsold_rate"], prob(a["p_sale_given_trigger"]), prob(a["p_sale_given_no_trigger"])),
        "%sx in the primary sample (p = %s, %s) and %sx on %d held-out sales" % (
            x2(a["lift"]), p4(a["fisher_p"]), verdict(a), x2(repl["A"]["lift"]), repl["A"]["n_sold"]),
        "odds ratio for Axis A: %s." % x2(mh),
    ]
    for tid, lab in (("A", "Axis A: Building Distress"), ("B1", "Axis B1: Sponsor Cross-Portfolio Spillover"),
                     ("B2", "Axis B2: ACRIS Mortgage/Hold Pressure"), ("A_AND_B", "A + B Combined")):
        phrases.append("| %s | **%s** | %sx | %s |" % (lab, verdict(mine[tid]), x2(mine[tid]["lift"]), p4(mine[tid]["fisher_p"])))
    missing += [ph for ph in phrases if ph not in brief]
    for tid in PRIMARY:
        tile = "%sx</div>" % x2(mine[tid]["lift"])
        if tile not in report or ("p %s" % p4(mine[tid]["fisher_p"])) not in report:
            missing.append("html tile " + tid)
    check("4.4", "every reported statistic matches the brief and the HTML", not missing,
          "%d results rows, %d replication rows, the verdict table, the Bayes worked example, the MH odds ratio and the 4 "
          "HTML scorecard tiles rebuilt from the recomputed values appear verbatim%s" % (
              len(TRIGGERS), len(rs), "" if not missing else "; missing: " + "; ".join(missing)[:400]))

    # ================================================================ 5. CRM handoff file
    tbl = con.execute("SELECT * FROM crm_handoff").df()
    same = list(tbl.columns) == list(crm.columns) and len(tbl) == len(crm) and \
        (tbl.astype(str).values == crm.astype(str).values).all()
    live = crm[crm.row_type == "live_watchlist"]
    ok = same and len(h) == len(pool) and set(h.bbl) == set(pool.bbl) and len(live) == 30 and not crm.bbl.duplicated().any() \
        and crm.bbl.str.fullmatch(r"1\d{9}").all()
    check("5.1", "CRM handoff rows", ok,
          "crm_handoff.csv = table crm_handoff: %d rows x %d columns; %d historical (every eligible sale, once) + %d live; "
          "BBLs unique and 10-digit" % (len(crm), len(crm.columns), len(h), len(live)))
    filled = {c: int((crm[c] != "").sum()) for c in FILL_IN if c in crm.columns}
    check("5.2", "CRM columns left blank", len(filled) == len(FILL_IN) and sum(filled.values()) == 0,
          "%d fill-in columns present, %d non-blank cells" % (len(filled), sum(filled.values())))
    fa = pd.concat([feats[feats.cohort == "SOLD"][["bbl", "signal_A", "hpd_class_c_win", "dob_ecb_count_win", "dob_hazardous_count_win", "refi_wall"]],
                    con.execute("SELECT bbl, signal_A, hpd_class_c_win, dob_ecb_count_win, dob_hazardous_count_win, refi_wall "
                                "FROM holdout_features WHERE cohort='SOLD_HOLDOUT'").df()]).set_index("bbl")
    j = h.set_index("bbl").join(fa)
    nbad = int(((j.signal_A_fired == "yes") != j.signal_A.astype(bool)).sum()
               + (j.hpd_class_c_in_window.astype(int) != j.hpd_class_c_win.astype(int)).sum()
               + (j.dob_ecb_in_window.astype(int) != j.dob_ecb_count_win.astype(int)).sum()
               + (j.dob_hazardous_in_window.astype(int) != j.dob_hazardous_count_win.astype(int)).sum()
               + ((j.refi_wall_4_10y == "yes") != j.refi_wall.astype(bool)).sum()
               + ((j.signal_A_fired == "yes") != (j.signal_date != "")).sum())
    smp = ((h.analysis_sample == "primary") == h.bbl.isin(sold)).all() and ((h.analysis_sample == "holdout") == h.bbl.isin(hs)).all()
    n_flag = int((h.signal_A_fired == "yes").sum())
    check("5.3", "CRM signal columns match the features", nbad == 0 and smp and (live.signal_A_fired == "yes").all(),
          "%d mismatches with features / holdout_features (signal_A, counts, refi wall, signal date present iff fired); "
          "%d flagged and %d unflagged sales; all %d live rows fired" % (nbad, n_flag, len(h) - n_flag, len(live)))
    spot = con.execute("SELECT bbl, publicly_credited_to_bkrea FROM capture_spotcheck").df().set_index("bbl")
    jj = h.set_index("bbl").join(spot, rsuffix="_spot", how="inner")
    yes = h[h.publicly_credited_to_bkrea == "yes"]
    ok = (set(h.publicly_credited_to_bkrea) <= {"yes", "no"} and (live.publicly_credited_to_bkrea == "").all()
          and (jj.publicly_credited_to_bkrea == jj.publicly_credited_to_bkrea_spot).all()
          and ((h.publicly_credited_to_bkrea == "yes") == (h.bkrea_page_match != "")).all())
    pg = con.execute("SELECT status, positive_control_500_columbus_ave FROM bkrea_pages").df()
    ok = ok and len(pg) == 13 and (pg.status == "200").all() and pg.positive_control_500_columbus_ave.astype(bool).any()
    check("5.4", "public-credit column is yes / no only", ok,
          "all 13 bkrea.com pages read (HTTP 200) and the matcher finds the known 500 Columbus Ave deal; historical rows: "
          "%d yes / %d no (%s); agrees with the %d-row spot-check; blank on live rows"
          % (len(yes), len(h) - len(yes), "; ".join(yes.address.str.title()) or "none", len(jj)))
    bad_words = []
    for name, text in (("CALIBRATION_BRIEF.md", brief), ("CRM_HANDOFF.md", crm_md), ("calibration_report.html", report)):
        for mt in re.finditer(r"missed lead", text, re.I):
            if not re.search(r"(not|never) a\s+$", text[max(0, mt.start() - 12):mt.start()], re.I):
                bad_words.append(name)
        if re.search(r"capture gap", text, re.I):
            bad_words.append(name)
    check("5.5", "framing: a non-match is never called a missed lead", not bad_words,
          "in the brief, the dictionary and the HTML, the two banned labels for a non-match occur only in negated form"
          if not bad_words else "violations in: " + ", ".join(sorted(set(bad_words))))
    doc_cols = [c for c in crm.columns if ("`%s`" % c) not in crm_md]
    numbers = ["%d rows x %d columns" % (len(crm), len(crm.columns)), "| `historical_sale` | %d |" % len(h),
               "%d have `signal_A_fired` = yes; the other %d are the comparison group" % (n_flag, len(h) - n_flag),
               "| `live_watchlist` | %d |" % len(live), "%d yes:" % len(yes)]
    numbers_brief = ["all %d eligible sales (%d flagged by Axis A, %d not) plus the %d live-watchlist" % (len(h), n_flag, len(h) - n_flag, len(live))]
    ok = not doc_cols and all(x in crm_md for x in numbers) and all(x in brief for x in numbers_brief)
    check("5.6", "data dictionary covers the file", ok,
          "all %d columns are defined in CRM_HANDOFF.md and its row counts match the CSV%s" % (
              len(crm.columns), "" if ok else "; undocumented: %s; missing counts: %s" % (
                  doc_cols, [x for x in numbers + numbers_brief if x not in crm_md and x not in brief])))

    # ================================================================ 6. root deliverables untouched
    man = json.load(open(os.path.join(HERE, "baseline_root_manifest.json")))
    changed = []
    for fn, sha in sorted(man["files"].items()):
        with open(os.path.join(ROOT, fn), "rb") as fh:
            if hashlib.sha256(fh.read()).hexdigest() != sha:
                changed.append(fn)
    base = man["base_commit"]
    gd = subprocess.run(["git", "diff", "--quiet", base, "--"] + sorted(man["files"]), cwd=ROOT)
    outside = [x for x in subprocess.run(["git", "diff", "--name-only", base], cwd=ROOT, capture_output=True, text=True).stdout.split()
               if not x.startswith("calibration/")]
    untracked = [x for x in subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True,
                                           text=True).stdout.split() if not x.startswith("calibration/")]
    check("6.1", "root deliverables byte-identical", not changed and gd.returncode == 0 and not outside and not untracked,
          ("%d root files match the SHA-256 baseline taken before any calibration code ran; git diff against %s is empty for "
           "them, and no path outside calibration/ changed" % (len(man["files"]), base[:7])) if not (changed or outside or untracked or gd.returncode)
          else "changed vs baseline: %s; git diff exit %d; changed outside calibration/: %s" % (changed, gd.returncode, outside + untracked))

    print("verify_calibration.py - calibration module gate (no timestamps; same database, same output)")
    for cid, name, ok, detail in results:
        print("[%s] %s %s: %s" % ("PASS" if ok else "FAIL", cid, name, detail))
    n_fail = sum(1 for r in results if not r[2])
    print("RESULT: %s" % ("ALL %d CHECKS PASSED" % len(results) if n_fail == 0 else "%d OF %d CHECKS FAILED" % (n_fail, len(results))))
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
