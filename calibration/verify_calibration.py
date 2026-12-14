"""Verification gate for the calibration module. Exit code 0 only if every check passes.

    python3 verify_calibration.py

Independent of the pipeline code: the statistics, trigger definitions and report formatting are
re-implemented here from PREREGISTRATION.md (nothing is imported from stage*.py or outputs_cal.py), then
compared with calibration.duckdb, with the cached raw responses in data/raw, with the first committed results and
with the text of the deliverables. Output has no timestamps, so the same database always prints the same report.
"""
import csv
import gzip
import hashlib
import html
import io
import json
import math
import os
import re
import subprocess
import sys
import urllib.parse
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
EXTRA_STAGES = ["recording_offices", "holdout_violation_coverage", "holdout_replication", "capture_spotcheck", "crm_handoff",
                "followup_sibling_sale", "recording_office_fix", "threshold_sweep"]
# post-hoc follow-up (PREREGISTRATION.md Addendum A): its decision rule, and the ledger stages whose requests decide it
# (acris_master_other_offices, the recording-office correction, also feeds its deed lookup)
FU_SUPPORT_LIFT, FU_ALPHA, FU_MIN_N = 0.40, 0.05, 10
FU_STAGES = ["hpd_contacts_holdout_controls", "hpd_contacts_sibling_search_holdout", "hpd_registrations_siblings_holdout",
             "acris_legals_outer_siblings_holdout", "acris_master_outer_deeds_holdout", "acris_parties_sibling_deeds",
             "hpd_contacts_sibling_owners", "acris_master_other_offices"]
# cohort and Axis B2 definitions (PREREGISTRATION.md), re-implemented for the recording-office checks
DEED_MIN, AMT_LO, AMT_HI = 1_000_000, 3_000_000, 30_000_000
SOLD_LO, SOLD_HI, CTRL_LO, CTRL_HI = date(2025, 1, 1), date(2026, 10, 31), date(2024, 7, 1), date(2026, 12, 1)
FIN_TYPES, HOLD_YEARS, REFI_LO, REFI_HI = ("MTGE", "M&CON", "AGMT"), 15, 4, 10
# the recording-office correction table: its samples, labels and the columns it compares
OFIX_LABEL = {"primary": "Primary", "held_out": "Held-out", "follow_up": "Follow-up (held-out, linked)"}
FLIP_COLS = ["on_to_off_sold", "off_to_on_sold", "on_to_off_ctrl", "off_to_on_ctrl"]
FILL_IN = ["crm_property_id", "crm_first_record_date", "date_first_aware", "owner_contacted", "first_owner_contact_date",
           "pitched", "pitch_date", "outcome", "lost_to", "pass_reason", "crm_notes"]
# post-hoc sweep (PREREGISTRATION.md Addendum B): its grid and search correction, re-implemented from the addendum
SW_KS, SW_COMPOSITE, SW_LO, SW_HI, SW_HOLD = (1, 2, 3, 5, 10), (2, 3, 5, 10), (2, 3, 4, 5), (7, 8, 10, 12), (3, 5, 10, 15)
SW_PERM, SW_SEED, SW_MIN, SW_TIE = 10_000, 42, 10, 1e-9
SW_COMP = {"E": "dob_ecb_count_win", "E1": "ecb_class1_swo_win", "D": "dob_haz_viol_win", "H": "hpd_class_c_win"}
SW_NAME = {"E": "ECB, any severity", "E1": "ECB Class 1 / stop work", "D": "DOB hazardous", "H": "HPD Class C"}
# cells that equal a pre-registered rule: (that rule on the features table, the held-out replication row it repeats)
SW_CURRENT = {"A1:E1>=1": ("ecb_class1_swo_win >= 1", "A_c1"), "A1:H>=1": ("hpd_class_c_win >= 1", "A_hpdc1"),
              "A2:sum>=3": ("severe_total_win >= 3", "A_sev3"), "A5:composite k=3": ("signal_A", "A"),
              "B2a:[4,10]": ("refi_wall", "B2_refi"), "B2b:[4,10]": ("refi_wall_mtge_only", "B2_refi_mtge"),
              "B2c:15y": ("long_hold", "B2_hold"), "B2d:refi OR hold": ("signal_B2", "B2")}
SW_AXIS = {"A": "Axis A", "B2": "Axis B2"}
SW_BLANK = ["lift", "lift_ci_lo", "lift_ci_hi", "odds_ratio", "or_ci_lo", "or_ci_hi", "z"]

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
            "fisher_p": p, "p_sale_given_trigger": r1 * PI / (r1 * PI + r0 * (1 - PI)) if r1 + r0 > 0 else float("nan"),
            "p_sale_given_no_trigger": (1 - r1) * PI / ((1 - r1) * PI + (1 - r0) * (1 - PI)) if r1 + r0 < 2 else float("nan")}


def verdict(s):
    if s["lift"] < WEAK_LIFT:
        return "FAIL (KILL)"
    if s["lift"] >= PASS_LIFT and s["fisher_p"] < ALPHA and s["n_triggered"] >= MIN_TRIG:
        return "PASS"
    return "WEAK / MIXED"


def fu_verdict(s, n_valid_sold):
    if n_valid_sold < FU_MIN_N or s["n_triggered"] < FU_MIN_N:
        return "NOT TESTABLE"
    if s["lift"] <= FU_SUPPORT_LIFT and s["fisher_p"] < FU_ALPHA:
        return "SUPPORTED"
    if s["lift"] < 1 and s["fisher_p"] < FU_ALPHA:
        return "DIRECTION CONFIRMED, WEAK"
    return "NOT SUPPORTED"


def git(*args):
    return subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True, text=True)


def close(x, y):
    return abs(float(x) - float(y)) <= TOL * max(1.0, abs(float(y)))


def D(x):
    if x is None or x is pd.NaT or (isinstance(x, float) and math.isnan(x)):
        return None
    if isinstance(x, pd.Timestamp):
        return x.date()
    if isinstance(x, str):
        return date.fromisoformat(x[:10])
    return x


def dates(s):
    return [D(x) for x in s]


def plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def cached(stage):
    """Every cached response of one ledger stage (data/raw/<stage>/): (request URL, rows) pairs."""
    out = []
    with open(os.path.join(HERE, "data", "raw", "index.tsv"), encoding="utf-8") as fh:
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 4 and p[1].startswith(stage + "/"):
                with gzip.open(os.path.join(HERE, "data", "raw", p[1]), "rt", encoding="utf-8") as g:
                    out.append((p[3], json.load(g)))
    return out


def t0_of(doc_date, rec_date):
    """T0 (PREREGISTRATION.md): the document date if it is not after recording and at most 365 days before it."""
    if doc_date is not None and rec_date is not None and doc_date <= rec_date and (rec_date - doc_date).days <= 365:
        return doc_date
    return rec_date


def b2_inputs(hist, obs):
    """Axis B2 per building from its ACRIS history (bbl, doc_type, document_amt, rec_date) as of obs (bbl -> date)."""
    by = dict(tuple(hist[hist.document_amt >= DEED_MIN].groupby("bbl")))
    out = {}
    for bbl, o in obs.items():
        g = by.get(bbl)
        g = g[g.rec_date <= o] if g is not None else hist.iloc[0:0]
        deeds = sorted(g.rec_date[g.doc_type == "DEED"])
        fin = sorted(g.rec_date[g.doc_type.isin(FIN_TYPES)])
        mt = sorted(g.rec_date[g.doc_type == "MTGE"])
        age, age_mt = [(o - x[-1]).days / 365.25 if x else None for x in (fin, mt)]
        cut = o - timedelta(days=round(HOLD_YEARS * 365.25))
        r = {"last_deed_date": deeds[-1] if deeds else None, "last_financing_date": fin[-1] if fin else None,
             "age": age, "age_mt": age_mt,
             "refi_wall": age is not None and REFI_LO <= age <= REFI_HI,
             "refi_wall_mtge_only": age_mt is not None and REFI_LO <= age_mt <= REFI_HI,
             "long_hold": not any(x > cut for x in deeds)}
        r["signal_B2"] = r["refi_wall"] or r["long_hold"]
        out[bbl] = r
    return out


def b2_mismatches(f, rb):
    """Cells where a features table disagrees with b2_inputs()."""
    n = 0
    for r in f.itertuples():
        x = rb[r.bbl]
        n += sum(D(getattr(r, k)) != x[k] for k in ("last_deed_date", "last_financing_date"))
        n += sum(bool(getattr(r, k)) != x[k] for k in ("refi_wall", "refi_wall_mtge_only", "long_hold", "signal_B2"))
    return n


def counts(g, trig):
    s_ = g.cohort.isin(["SOLD", "SOLD_HOLDOUT"])
    return int((trig & s_).sum()), int((~trig & s_).sum()), int((trig & ~s_).sum()), int((~trig & ~s_).sum())


def in_window(pairs, deeds):
    """Subjects with a deed on one of their sibling lots inside the subject's window."""
    j = pairs.merge(deeds.rename(columns={"bbl": "sib_bbl"})[["sib_bbl", "rec_date"]], on="sib_bbl")
    return set(j.bbl[(j.rec_date >= j.win_lo) & (j.rec_date <= j.win_hi)])


def ofix_side(r, tag):
    base = "%d/%d vs %d/%d" % (r["a_" + tag], r["n_sold"], r["c_" + tag], r["n_unsold"])
    if r.get("lift_" + tag) is None:
        return base
    return "%s, %sx [%s, %s], p %s" % (base, x2(r["lift_" + tag]), x2(r["lift_ci_lo_" + tag]), x2(r["lift_ci_hi_" + tag]),
                                       p4(r["fisher_p_" + tag]))


def ofix_verdict(v):
    return "exploratory" if v.startswith("exploratory") else ("counts only" if v.startswith("COUNTS ONLY") else v)


def sw_band(v, lo, hi):
    v = pd.to_numeric(pd.Series(v), errors="coerce").to_numpy(dtype=float)
    return (v >= lo) & (v <= hi)


def sw_hold(g, h):
    """No DEED of $1M+ recorded in the h years before obs (none on record counts as none)."""
    return np.array([D(ld) is None or D(ld) <= o - timedelta(days=round(h * 365.25)) for ld, o in zip(g.last_deed, g.obs)],
                    dtype=bool)


def sw_cells():
    """Addendum B's grid in its order: (axis, family, cell_id, label, rule on a sweep frame)."""
    out = []
    for s_, nm in SW_NAME.items():
        for k in SW_KS:
            out.append(("A", "single", "A1:%s>=%d" % (s_, k), "%s >= %d" % (nm, k), lambda g, s_=s_, k=k: g[s_].to_numpy() >= k))
    for k in SW_KS:
        out.append(("A", "sum_all", "A2:sum>=%d" % k, "ECB + DOB hazardous + HPD C >= %d" % k,
                    lambda g, k=k: (g.E + g.D + g.H).to_numpy() >= k))
    for k in SW_KS:
        out.append(("A", "sum_severe", "A3:severe>=%d" % k, "ECB Class 1 + DOB hazardous + HPD C >= %d" % k,
                    lambda g, k=k: (g.E1 + g.D + g.H).to_numpy() >= k))
    for m in (2, 3):
        out.append(("A", "breadth", "A4:sources>=%d" % m, "filings from at least %d of ECB, DOB hazardous, HPD C" % m,
                    lambda g, m=m: ((g.E > 0).astype(int) + (g.D > 0).astype(int) + (g.H > 0).astype(int)).to_numpy() >= m))
    for k in SW_COMPOSITE:
        out.append(("A", "composite", "A5:composite k=%d" % k, "ECB Class 1 + DOB hazardous >= 1, or all filings >= %d" % k,
                    lambda g, k=k: ((g.E1 + g.D >= 1) | (g.E + g.D + g.H >= k)).to_numpy()))
    for fam, pre, col, nm in (("refi_all", "B2a", "age", "any financing"), ("refi_mtge", "B2b", "age_m", "MTGE only")):
        for lo in SW_LO:
            for hi in SW_HI:
                out.append(("B2", fam, "%s:[%d,%d]" % (pre, lo, hi), "last %s %d-%d years before" % (nm, lo, hi),
                            lambda g, col=col, lo=lo, hi=hi: sw_band(g[col], lo, hi)))
    for h_ in SW_HOLD:
        out.append(("B2", "hold", "B2c:%dy" % h_, "no deed of $1M+ in the %d years before" % h_, lambda g, h_=h_: sw_hold(g, h_)))
    out += [("B2", "combo", "B2d:refi OR hold", "refi 4-10 y OR no deed in 15 y", lambda g: sw_band(g.age, 4, 10) | sw_hold(g, 15)),
            ("B2", "combo", "B2d:refi AND hold", "refi 4-10 y AND no deed in 15 y", lambda g: sw_band(g.age, 4, 10) & sw_hold(g, 15)),
            ("B2", "combo", "B2d:refi AND NOT hold", "refi 4-10 y AND a deed within 15 y",
             lambda g: sw_band(g.age, 4, 10) & ~sw_hold(g, 15))]
    return out


def sw_z(a, b, c, d):
    """Woolf z = ln(OR) / SE(ln OR), +0.5 on every cell of a table that has a zero cell (vectorized)."""
    a, b, c, d = (np.asarray(x, dtype=float) for x in (a, b, c, d))
    k = np.where(np.minimum(np.minimum(a, b), np.minimum(c, d)) == 0, 0.5, 0.0)
    a, b, c, d = a + k, b + k, c + k, d + k
    return np.log(a * d / (b * c)) / np.sqrt(1 / a + 1 / b + 1 / c + 1 / d)


def sw_label(r):
    return "%s%s" % (r["label"], " (current: `%s`)" % r["current_rule"] if isinstance(r["current_rule"], str) else "")


def sw_shown(g):
    """The brief's table: per axis the 5 strongest positive eligible cells, then the 2 strongest negative ones."""
    el, out = g[g.eligible.astype(bool)], []
    for ax in ("A", "B2"):
        e = el[el.axis == ax]
        out.append(e[e.z > 0].sort_values(["z", "n_triggered", "grid_order"], ascending=[False, False, True]).head(5))
        out.append(e[e.z < 0].sort_values(["z", "n_triggered", "grid_order"], ascending=[True, False, True]).head(2))
    return pd.concat(out)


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
    inwin = ev[ev.axis.isin(["A", "B1", "B1F"])]
    early = int((inwin.signal_date < inwin.win_lo).sum())
    check("1.1", "anti-lookahead: feature records dated after T0-180d", late == 0 and bad_win == 0,
          "%d of %s feature_events rows (SOLD, UNSOLD, SOLD_HOLDOUT, UNSOLD_HOLDOUT) are dated after T0-180d; %d rows carry a "
          "window other than [T0-545d, T0-180d]" % (late, "{:,}".format(len(ev)), bad_win))
    check("1.2", "anti-lookahead: Axis A / B1 / follow-up records inside the window", early == 0,
          "%d of %s Axis A, B1 and follow-up (B1F) evidence rows are dated before T0-545d" % (early, "{:,}".format(len(inwin))))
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

    adds = git("log", "--reverse", "--format=%H", "-S## Addendum A", "--", "calibration/PREREGISTRATION.md").stdout.split()
    add_c = adds[0] if adds else None
    probs = []
    if not add_c:
        probs.append("no commit adds Addendum A")
    else:
        add_text = git("show", "%s:calibration/PREREGISTRATION.md" % add_c).stdout
        if not prereg.startswith(add_text):
            probs.append("PREREGISTRATION.md was edited above its end since the addendum commit")
        if "calibration/stage7_followup.py" in git("ls-tree", "-r", "--name-only", add_c, "calibration/").stdout.split():
            probs.append("follow-up code already in the addendum commit")
        code_c = git("log", "--diff-filter=A", "--format=%H", "--", "calibration/stage7_followup.py").stdout.split()
        if code_c and git("merge-base", "--is-ancestor", add_c, code_c[-1]).returncode != 0:
            probs.append("follow-up code committed before the addendum")
        add_ts = pd.Timestamp(git("show", "-s", "--format=%cI", add_c).stdout.strip())
        led = pd.read_csv(os.path.join(HERE, "logs", "http_ledger.tsv"), sep="\t", dtype=str)
        fu_led = led[led.stage.isin(FU_STAGES)]
        n_before = int((pd.to_datetime(fu_led.ts_utc) <= add_ts).sum())
        if fu_led.empty or n_before:
            probs.append("%d of %d follow-up requests predate the addendum commit" % (n_before, len(fu_led)))
        s7 = open(os.path.join(HERE, "stage7_followup.py")).read()
        thr7 = re.search(r"SUPPORT_LIFT = ([\d.]+).*?ALPHA = ([\d.]+).*?MIN_N = (\d+)", s7, re.S)
        if not thr7 or tuple(float(x) for x in thr7.groups()) != (FU_SUPPORT_LIFT, FU_ALPHA, float(FU_MIN_N)):
            probs.append("stage7 thresholds differ from 0.40 / 0.05 / 10")
        for ph in ("**SUPPORTED** (usable as a negative signal): lift <= 0.40", "Fisher p < 0.05",
                   "fewer than 10 linkage-valid held-out SOLD buildings, or fewer than 10 triggered buildings"):
            if ph not in add_text:
                probs.append("addendum lacks: %s" % ph)
    check("1.7", "post-hoc follow-up registered before its code and its data", not probs,
          ("Addendum A first committed in %s; that commit holds no follow-up code, the file has only been appended to since, "
           "all %d follow-up requests in the ledger are timestamped after it, and the decision rule in stage7_followup.py "
           "(0.40 / 0.05 / 10) matches the addendum" % (add_c[:7], len(fu_led))) if not probs else "; ".join(probs))

    adb = git("log", "--reverse", "--format=%H", "-S## Addendum B", "--", "calibration/PREREGISTRATION.md").stdout.split()
    add_b = adb[0] if adb else None
    add_b_short = git("rev-parse", "--short", add_b).stdout.strip() if add_b else "?"
    probs = []
    if not add_b:
        probs.append("no commit adds Addendum B")
    else:
        b_text = git("show", "%s:calibration/PREREGISTRATION.md" % add_b).stdout
        if not prereg.startswith(b_text):
            probs.append("PREREGISTRATION.md was edited above its end since the Addendum B commit")
        tree_b = git("ls-tree", "-r", "--name-only", add_b, "calibration/").stdout.split()
        if "calibration/stage9_sweep.py" not in tree_b:
            probs.append("stage9_sweep.py is not in the Addendum B commit")
        elif git("show", "%s:calibration/stage9_sweep.py" % add_b).stdout != open(os.path.join(HERE, "stage9_sweep.py"), encoding="utf-8").read():
            probs.append("stage9_sweep.py changed after the Addendum B commit")
        if "calibration/sweep_grid.csv" in tree_b or "post-hoc sweep" in git("show", "%s:calibration/CALIBRATION_BRIEF.md" % add_b).stdout.lower():
            probs.append("sweep results already in the Addendum B commit")
        blob = subprocess.run(["git", "show", "%s:calibration/calibration.duckdb" % add_b], cwd=ROOT, capture_output=True).stdout
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            pth = os.path.join(td, "at_addendum_b.duckdb")
            with open(pth, "wb") as fh:
                fh.write(blob)
            c0 = duckdb.connect(pth, read_only=True) if blob else None
            tabs0 = {r_[0] for r_ in c0.execute("SELECT table_name FROM information_schema.tables").fetchall()} if c0 else set()
            if c0:
                c0.close()
        if not tabs0 or {"sweep_grid", "sweep_winners"} & tabs0:
            probs.append("the database committed with Addendum B is missing or already holds sweep tables")
        t_ = re.sub(r"\s+", " ", b_text)
        for ph in ("Committed before any cell below was computed with the real SOLD / UNSOLD labels",
                   "k in {1, 2, 3, 5, 10}", "k in {2, 3, 5, 10}", "lo in {2, 3, 4, 5}, hi in {7, 8, 10, 12}", "h in {3, 5, 10, 15}",
                   "36 cells.", "39 cells.", "10,000 permutations", "default_rng(42)", "T >= |z| - 1e-9",
                   "at least 10 primary buildings trigger and at least 10 do not",
                   "the winner is the eligible cell with the largest positive z",
                   "Ties go to the cell with more triggered buildings, then to the first in grid order",
                   "Only the winner's rule is computed on the held-out sample", "Holm-adjusted p across the two held-out tests"):
            if ph not in t_:
                probs.append("addendum lacks: " + ph)
        s9 = open(os.path.join(HERE, "stage9_sweep.py"), encoding="utf-8").read()
        for ln in ("KS = %s" % (SW_KS,), "COMPOSITE_KS = %s" % (SW_COMPOSITE,), "BAND_LO, BAND_HI = %s, %s" % (SW_LO, SW_HI),
                   "HOLD_YEARS = %s" % (SW_HOLD,), "N_PERM, SEED, MIN_CELL, TIE_TOL = 10_000, %d, %d, 1e-9" % (SW_SEED, SW_MIN)):
            if ln not in s9:
                probs.append("stage9_sweep.py lacks: " + ln)
        if ("Addendum B was committed in %s before the grid was run on the real sold / unsold labels" % add_b_short) not in brief \
                or ("design committed in %s before the grid was run on the real labels" % add_b_short) not in report:
            probs.append("the brief or the HTML does not name the Addendum B commit")
    check("1.8", "post-hoc sweep registered before its results", not probs,
          ("Addendum B first committed in %s together with stage9_sweep.py, which is byte-identical today; that commit holds "
           "no sweep result (no sweep_grid.csv, no sweep tables in its database, no sweep in its brief); the file has only "
           "been appended to since; the grid, the 10,000-shuffle correction and the winner rule in stage9_sweep.py match the "
           "addendum, and the brief and the HTML name the commit. The repository cannot show when the grid was first run on "
           "the real labels" % add_b_short) if not probs else "; ".join(probs))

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
    # every ACRIS recording office (recorded_borough is the office a document was filed in, not the lot's borough)
    ma = con.execute("SELECT * FROM acris_master_all").df()
    ma["rec_date"], ma["doc_date"] = dates(ma.rec_date), dates(ma.doc_date)
    m = ma[["document_id", "doc_type", "rec_date", "document_amt", "percent_trans"]]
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
          "%d DEEDs of $1M+ recorded 2024-07-01..2026-12-01 in the full ACRIS history (every recording office) of the %d controls"
          % (nbad, len(uns) + len(hu)))

    pp = dict(con.execute("SELECT k, v FROM pull_params").fetchall())
    ulo, uhi = date.fromisoformat(pp["union_lo"]), date.fromisoformat(pp["union_hi"])
    cov_lo = date.fromisoformat(pp["slice_lo"]) if "slice_lo" in pp else ulo
    wins = pd.concat([con.execute("SELECT win_lo, win_hi FROM features").df(), con.execute("SELECT win_lo, win_hi FROM holdout_cohort").df()])
    wlo, whi = min(D(x) for x in wins.win_lo), max(D(x) for x in wins.win_hi)
    ok = wlo >= cov_lo and whi <= uhi
    if "slice_lo" in pp:
        shi = date.fromisoformat(pp["slice_hi"])
        ok = ok and shi == ulo - timedelta(days=1) and all(
            ("%s'" % a) in pp[k] and ("%s'" % b) in pp[k] for k, a, b in [
                ("ecb_mn_slice_where", cov_lo.strftime("%Y%m%d"), shi.strftime("%Y%m%d")),
                ("dob_haz_mn_slice_where", cov_lo.strftime("%Y%m%d"), shi.strftime("%Y%m%d")),
                ("hpd_c_mn_slice_where", cov_lo.isoformat() + "T00:00:00", shi.isoformat() + "T23:59:59")])
    check("2.5", "violation pulls cover every window", ok,
          ("every primary and held-out window lies inside %s..%s, the span of the Manhattan ECB / DOB / HPD-C pulls "
           "(main pull from %s%s)" % (wlo, whi, ulo, (", plus the slice %s..%s for held-out windows that start earlier" % (cov_lo, pp["slice_hi"]))
                                       if "slice_lo" in pp else "")) if ok else
          "windows span %s..%s but the pulls cover %s..%s, or the slice is not contiguous with the main pull" % (wlo, whi, cov_lo, uhi))

    # 2.6 every ACRIS recording office is read (correction of 2026-12-14)
    dp = dict(con.execute("SELECT k, v FROM design_params").fetchall())
    aud = dict(con.execute("SELECT k, n FROM recording_office_audit").fetchall())
    mo = con.execute("SELECT document_id, recorded_office FROM acris_master_other_offices").df()
    n_mn = con.execute("SELECT count(*) FROM acris_master_mn").fetchone()[0]
    probs = []
    oth = ma[ma.recorded_office != "1"]
    if (len(ma) != n_mn + len(mo) or ma.document_id.duplicated().any() or int((ma.recorded_office == "1").sum()) != n_mn
            or set(mo.recorded_office) - {"2", "3", "4", "5"}
            or set(zip(oth.document_id, oth.recorded_office)) != set(zip(mo.document_id, mo.recorded_office))):
        probs.append("acris_master_all is not the office-1 table plus every other office, each document once")
    want = dp["master_where"].replace("recorded_borough=1 AND", "(recorded_borough IS NULL OR recorded_borough!=1) AND", 1)
    pages = cached("acris_master_other_offices")
    qs = [urllib.parse.parse_qs(urllib.parse.urlsplit(u).query) for u, _ in pages]
    raw = [x for _, rows in pages for x in rows]
    pg = sorted((int(q.get("$offset", ["0"])[0]), int(q.get("$limit", ["0"])[0]), len(r)) for q, (_, r) in zip(qs, pages))
    if (not dp["master_where"].startswith("recorded_borough=1 AND") or dp.get("master_other_offices_where") != want
            or {q.get("$where", [""])[0] for q in qs} != {want} or not pg or pg[-1][2] >= pg[-1][1]):
        probs.append("the other-office request does not repeat the office-1 filters, or its last page is full")
    if (len(raw) != aud["other_office_rows_raw"] or len(mo) != aud["other_office_documents"]
            or {x["document_id"] for x in raw} != set(mo.document_id)
            or not set(zip(mo.document_id, mo.recorded_office)) <= {(x["document_id"], str(x.get("recorded_borough"))) for x in raw}):
        probs.append("acris_master_other_offices differs from its cached response")
    # Axis B2 rebuilt for every primary and held-out building from its full ACRIS history, every office
    hist = {}
    for k_, t in (("all", "acris_master_all"), ("office1", "acris_master_mn")):
        x = con.execute("SELECT document_id, doc_type, document_amt, rec_date FROM %s WHERE document_amt >= %d" % (t, DEED_MIN)).df()
        x["rec_date"] = dates(x.rec_date)
        hist[k_] = x[x.rec_date.notna()]
    lgP = con.execute("SELECT DISTINCT document_id, bbl FROM cohort_legals_full").df()
    lgH = con.execute("SELECT DISTINCT document_id, bbl FROM holdout_legals_full").df()
    fP, fH = con.execute("SELECT * FROM features").df(), con.execute("SELECT * FROM holdout_features").df()
    obsP, obsH = dict(zip(fP.bbl, dates(fP.obs_date))), dict(zip(fH.bbl, dates(fH.obs_date)))
    b2P, b2H = (b2_inputs(lg_.merge(hist["all"], on="document_id"), ob) for lg_, ob in ((lgP, obsP), (lgH, obsH)))
    nb2 = b2_mismatches(fP, b2P) + b2_mismatches(fH, b2H)
    if nb2:
        probs.append("%d Axis B2 cells differ from the rebuild" % nb2)
    # sale dates and the sale frame, with every office: whole-lot DEEDs of $3M-$30M recorded in the SOLD window
    pool_all = con.execute("SELECT bbl, t0 FROM sold_eligible_pool").df()
    t0p = dict(zip(pool_all.bbl, dates(pool_all.t0)))
    q = ma[(ma.recorded_office != "1") & (ma.doc_type == "DEED") & (ma.document_amt >= AMT_LO) & (ma.document_amt <= AMT_HI)
           & ma.rec_date.notna()]
    q = q[(q.rec_date >= SOLD_LO) & (q.rec_date <= SOLD_HI) & ~(q.percent_trans.notna() & ~q.percent_trans.isin([0, 100]))]
    lr = con.execute("SELECT DISTINCT document_id, bbl FROM acris_legals_mn_recent WHERE NOT (coalesce(air_rights, '') = 'Y' "
                     "OR coalesce(subterranean_rights, '') = 'Y' OR coalesce(partial_lot, '') = 'P')").df()
    qj = q.merge(lr, on="document_id")
    qj["t0"] = [t0_of(a_, b_) for a_, b_ in zip(qj.doc_date, qj.rec_date)]
    moved = sorted({b_ for b_, t_ in zip(qj.bbl, qj.t0) if b_ in t0p and t_ < t0p[b_]})
    if moved or aud["eligible_sales_t0_moved"] != 0:
        probs.append("an earlier deed under another office moves T0 for %s" % moved)
    pl = con.execute("SELECT bbl, bldgclass, ownername, bldgarea FROM pluto_mn").df()
    gq = qj[~qj.bbl.isin(set(t0p))].merge(pl, on="bbl")
    cls, own = gq.bldgclass.fillna(""), gq.ownername.fillna("").str.upper().str.strip()
    gq = gq[~(cls.str.startswith("R") | (own == "") | (own == "UNAVAILABLE OWNER") | own.str.contains("CONDO", regex=False)
              | (pd.to_numeric(gq.bldgarea).fillna(0) > 250_000)) & cls.str[:1].isin(scope)]
    gq = gq.sort_values(["bbl", "t0", "document_id"]).drop_duplicates("bbl")
    gap = con.execute("SELECT * FROM sale_frame_office_gap").df()
    if (set(zip(gq.bbl, gq.document_id, gq.recorded_office, gq.t0)) != set(zip(gap.bbl, gap.document_id, gap.recorded_office, dates(gap.t0)))
            or len(gap) != aud["frame_gap_lots"] or aud["scope_pool_lots"] != len(pool)):
        probs.append("sale_frame_office_gap differs from the rebuilt list")
    crm_lines = crm_md.splitlines()
    if not all(any(ln.startswith("| %s | " % r.bbl) and ln.endswith("| %s | %s |" % (r.document_id, r.recorded_office))
                   for ln in crm_lines) for r in gap.itertuples()):
        probs.append("CRM_HANDOFF.md does not list every frame-gap sale")
    dm = ma[(ma.doc_type == "DEED") & (ma.document_amt >= DEED_MIN)].merge(
        con.execute("SELECT DISTINCT document_id FROM acris_legals_mn_recent").df(), on="document_id")
    n_dm, n_dmo = dm.document_id.nunique(), dm[dm.recorded_office != "1"].document_id.nunique()
    if (n_dm, n_dmo) != (aud["mn_deeds_1m_docid_2023_2026"], aud["mn_deeds_1m_docid_2023_2026_other_office"]):
        probs.append("audit counts")
    for ph in ("%d of the %s Manhattan deeds of $1M+ with 2023-2026 document IDs (%s)" % (n_dmo, "{:,}".format(n_dm), pct(n_dmo / n_dm)),
               "**The sale frame missed %s:**" % plural(len(gq), "sale"),
               "against %d in the frame (%s of the total)" % (len(pool), pct(len(gq) / (len(gq) + len(pool))))):
        if ph not in brief:
            probs.append("brief lacks: " + ph)
    check("2.6", "every ACRIS recording office is read", not probs,
          ("acris_master_all = %s office-1 + %s other-office documents (offices %s), each once; the other-office pull repeats the "
           "office-1 filters and matches its cached response (%s rows); Axis B2 rebuilt from the full ACRIS history of all %s "
           "primary and held-out buildings matches; no eligible sale's T0 moves; the %s the frame missed (%s of %s Manhattan "
           "deeds of $1M+ carry another office) rebuild exactly and are listed in CRM_HANDOFF.md" % (
               "{:,}".format(n_mn), "{:,}".format(len(mo)), "/".join(sorted(set(mo.recorded_office))), "{:,}".format(len(raw)),
               "{:,}".format(len(fP) + len(fH)), plural(len(gq), "sale"), n_dmo, "{:,}".format(n_dm)))
          if not probs else "; ".join(probs)[:600])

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

    # 4.5 coverage correction: replication as first reported = the same evidence with filings before union_lo dropped
    fx = con.execute("SELECT * FROM replication_coverage_fix").df().set_index("trigger_id")
    hf2 = con.execute("SELECT * FROM holdout_features").df()
    hf2["cohort"] = np.where(hf2.cohort == "SOLD_HOLDOUT", "SOLD", "UNSOLD")
    e0 = ev_a[ev_a.cohort.isin(["SOLD_HOLDOUT", "UNSOLD_HOLDOUT"]) & (ev_a.signal_date >= ulo)]
    c0 = e0.groupby(["bbl", "component"])["n"].sum().unstack(fill_value=0)
    t0f = hf2.drop(columns=["dob_ecb_count_win", "ecb_class1_swo_win", "dob_haz_viol_win", "hpd_class_c_win", "dob_hazardous_count_win",
                            "severe_total_win"]).set_index("bbl").join(c0).fillna(
        {k: 0 for k in ("dob_ecb_count_win", "ecb_class1_swo_win", "dob_haz_viol_win", "hpd_class_c_win")})
    for k in ("dob_ecb_count_win", "ecb_class1_swo_win", "dob_haz_viol_win", "hpd_class_c_win"):
        if k not in t0f.columns:
            t0f[k] = 0
    t0f["dob_hazardous_count_win"] = t0f.ecb_class1_swo_win + t0f.dob_haz_viol_win
    t0f["severe_total_win"] = t0f.dob_ecb_count_win + t0f.dob_haz_viol_win + t0f.hpd_class_c_win
    mism5 = []
    for tid in rs.index:
        trig = TRIGGERS[tid][1](t0f).astype(bool)
        s_ = t0f.cohort == "SOLD"
        r0 = stats2x2(int((trig & s_).sum()), int((~trig & s_).sum()), int((trig & ~s_).sum()), int((~trig & ~s_).sum()))
        for k_db, k in (("a_before", "a_sold_trig"), ("c_before", "c_unsold_trig"), ("lift_before", "lift"), ("fisher_p_before", "fisher_p")):
            if not close(r0[k], fx.loc[tid, k_db]):
                mism5.append("%s.%s" % (tid, k_db))
        for k_db, k in (("a_after", "a_sold_trig"), ("c_after", "c_unsold_trig"), ("lift_after", "lift"), ("fisher_p_after", "fisher_p")):
            if not close(repl[tid][k], fx.loc[tid, k_db]):
                mism5.append("%s.%s" % (tid, k_db))
        if bool(fx.loc[tid, "changed"]) != ((r0["a_sold_trig"], r0["c_unsold_trig"]) != (repl[tid]["a_sold_trig"], repl[tid]["c_unsold_trig"])):
            mism5.append("%s.changed" % tid)
    n_in = int((ev_a.cohort.isin(["SOLD_HOLDOUT", "UNSOLD_HOLDOUT"]) & (ev_a.signal_date < ulo)).sum())
    n_chg = int(fx.changed.sum())
    phrase = ("None of them falls inside any held-out building's window, so this correction changed no replicated number and "
              "nothing in the CRM file." if n_in == 0 and n_chg == 0 else
              "%d of them fall inside a held-out window; %d replicated triggers changed" % (n_in, n_chg))
    if "slice_lo" in pp and phrase not in brief:
        mism5.append("brief sentence")
    check("4.5", "held-out coverage correction recomputed", not mism5,
          "%d replicated triggers rebuilt with and without the filings dated before %s: %d held-out evidence rows come from the "
          "added days, %d triggers changed; %s" % (
              len(rs), ulo, n_in, n_chg, "replication_coverage_fix and the brief agree" if not mism5 else "mismatches: " + ", ".join(mism5)))

    # 4.6 post-hoc follow-up (Addendum A), rebuilt from its link, deed and evidence tables
    fl = con.execute("SELECT * FROM followup_linkage").df()
    fe = con.execute("SELECT * FROM followup_features").df()
    fs = con.execute("SELECT * FROM followup_stats").df().set_index("trigger_id")
    lk = con.execute("SELECT * FROM followup_sibling_links").df()
    clu = con.execute("SELECT sponsor_key, is_mega FROM followup_sponsor_clusters").df()
    alld = con.execute("SELECT * FROM followup_sibling_deeds_all").df()
    sd2 = con.execute("SELECT * FROM followup_sibling_deeds").df()
    mm = ma[["document_id", "doc_type", "document_amt", "rec_date", "recorded_office"]]
    lgs = pd.concat([con.execute("SELECT document_id, bbl FROM %s" % t).df() for t in
                     ("acris_legals_mn_recent", "acris_legals_outer_siblings", "acris_legals_outer_siblings_holdout")]).drop_duplicates()
    probs = []
    # the deed list: every DEED >= $1M, under any recording office, conveying a linked sibling lot
    e2 = mm[(mm.doc_type == "DEED") & (mm.document_amt >= DEED_MIN)].merge(lgs[lgs.bbl.isin(set(lk.sib_bbl))], on="document_id")
    if set(zip(e2.document_id, e2.bbl, e2.recorded_office)) != set(zip(alld.document_id.astype(str), alld.bbl, alld.recorded_office)):
        probs.append("followup_sibling_deeds_all is not every DEED >= $1M (any office) on a linked sibling lot")
    valid = fl[fl.b1_linkage_valid.astype(bool)]
    if set(valid.bbl) != set(fe.bbl) or set(fe.cohort) - {"SOLD_HOLDOUT", "UNSOLD_HOLDOUT"} or set(fe.bbl) & set(coh.bbl):
        probs.append("population")
    if set(lk.via_key) & set(clu.loc[clu.is_mega.astype(bool), "sponsor_key"]) or not set(lk.via_key) <= set(clu.sponsor_key):
        probs.append("a link runs through a quarantined or unknown key")
    if (lk.sib_bbl == lk.bbl).any():
        probs.append("self-link")
    # every in-window deed on a linked sibling, rebuilt here
    w = fe[["bbl", "win_lo", "win_hi"]].copy()
    w["win_lo"], w["win_hi"] = w.win_lo.map(D), w.win_hi.map(D)
    pr = lk[["bbl", "sib_bbl"]].drop_duplicates().merge(w, on="bbl")
    alld["rec_date"] = alld.rec_date.map(D)
    exp = pr.merge(alld.rename(columns={"bbl": "sib_bbl"}), on="sib_bbl")
    exp = exp[(exp.rec_date >= exp.win_lo) & (exp.rec_date <= exp.win_hi)]
    b1f = ev[ev.axis == "B1F"]
    got = set(zip(b1f.bbl, b1f.via_sibling_bbl, b1f.source_id, b1f.signal_date))
    want = set(zip(exp.bbl, exp.sib_bbl, exp.document_id.astype(str), exp.rec_date))
    if got != want or len(b1f) != len(got):
        probs.append("B1F evidence differs from the rebuilt set (%d vs %d)" % (len(got), len(want)))
    j = b1f.merge(mm, left_on="source_id", right_on="document_id", how="left")
    if j.document_id.isna().any() or (j.doc_type != "DEED").any() or (j.document_amt.astype(float) < 1_000_000).any() \
            or (j.rec_date != j.signal_date).any():
        probs.append("a B1F deed is not an ACRIS DEED >= $1M recorded on its signal date")
    on_deed = set(zip(lgs.document_id.astype(str), lgs.bbl))
    if not all((a, b) in on_deed for a, b in zip(b1f.source_id, b1f.via_sibling_bbl)):
        probs.append("a B1F deed does not convey its sibling lot")
    if set(zip(sd2.bbl, sd2.sib_bbl, sd2.document_id.astype(str))) != set(zip(b1f.bbl, b1f.via_sibling_bbl, b1f.source_id)):
        probs.append("followup_sibling_deeds differs from the evidence rows")
    flag = fe.bbl.isin(set(b1f.bbl))
    sold_side = fe.bbl.isin(set(sd2.loc[sd2.side == "sponsor sold", "bbl"]))
    if (flag != fe.sibling_sale_win.astype(bool)).any() or (sold_side != fe.sibling_sale_by_sponsor_win.astype(bool)).any():
        probs.append("per-building flags")
    if set(sd2.side) - {"sponsor sold", "sponsor bought", "unclear"}:
        probs.append("side labels")
    sold_m = fe.cohort == "SOLD_HOLDOUT"
    n_vs = int(sold_m.sum())
    fu_rows = {}
    for tid, col in (("H_S", flag), ("H_S_sponsor_sold", sold_side)):
        a_, b_, c_, d_ = int((col & sold_m).sum()), int((~col & sold_m).sum()), int((col & ~sold_m).sum()), int((~col & ~sold_m).sum())
        db = fs.loc[tid]
        if (a_, b_, c_, d_) != (int(db.a_sold_trig), int(db.b_sold_not), int(db.c_unsold_trig), int(db.d_unsold_not)):
            probs.append("%s counts" % tid)
            continue
        head = "| %s | %s (%d/%d) | %s (%d/%d) |" % (db.trigger, pct(a_ / (a_ + b_)), a_, a_ + b_, pct(c_ / (c_ + d_)), c_, c_ + d_)
        if tid == "H_S_sponsor_sold" and a_ + c_ < FU_MIN_N:
            v = "COUNTS ONLY (fewer than %d triggered)" % FU_MIN_N
            if db.verdict != v:
                probs.append("%s verdict" % tid)
            fu_rows[tid] = head + " n/a | n/a | n/a | **%s** |" % v
            continue
        r_ = stats2x2(a_, b_, c_, d_)
        v = fu_verdict(r_, n_vs)
        bad = [k for k, x in r_.items() if not close(x, db[k])]
        if bad or v != db.verdict:
            probs.append("%s stats %s" % (tid, bad + ([] if v == db.verdict else ["verdict"])))
        fu_rows[tid] = head + " %sx [%s, %s] | %s [%s, %s] | %s | **%s** |" % (
            x2(r_["lift"]), x2(r_["lift_ci_lo"]), x2(r_["lift_ci_hi"]), x2(r_["odds_ratio"]), x2(r_["or_ci_lo"]), x2(r_["or_ci_hi"]),
            p4(r_["fisher_p"]), v)
    hrow = fs.loc["H_S"]
    fu_phr = list(fu_rows.values()) + [
        "the Axis B1 verdict above (%s) is unchanged" % cs.loc["B1", "verdict"],
        "it is **%s**: %sx (p = %s)" % (hrow.verdict, x2(hrow.lift), p4(hrow.fisher_p)),
        "%d of the %d held-out sales" % (n_vs, int((fl.cohort == "SOLD_HOLDOUT").sum()))]
    miss6 = [x for x in fu_phr if x not in brief]
    if ('<span class="chip expl">%s</span> %sx, p %s' % (hrow.verdict, x2(hrow.lift), p4(hrow.fisher_p))) not in report:
        miss6.append("html")
    check("4.6", "post-hoc follow-up recomputed (held-out only)", not probs and not miss6,
          ("%d linkage-valid held-out buildings (%d SOLD / %d controls, none from the primary sample); every link uses a "
           "non-quarantined key; the deed list holds every ACRIS DEED >= $1M, under any recording office, on a linked sibling "
           "(%d), and the %d in-window sibling-deed rows are rebuilt from it and the links; 2x2 counts, statistics and the "
           "Addendum A decision (%s, lift %sx, p %s) match followup_stats, and the table rows and the B1-unchanged line appear "
           "in the brief and the HTML" % (
               len(fe), n_vs, len(fe) - n_vs, len(alld), len(b1f), hrow.verdict, x2(hrow.lift), p4(hrow.fisher_p)))
          if not (probs or miss6) else "; ".join(probs + ["missing in brief/html: %s" % m for m in miss6])[:600])

    # 4.7 recording-office correction: every affected number as first reported and as corrected, rebuilt here
    ofx = con.execute("SELECT * FROM recording_office_fix").df()
    ofl = con.execute("SELECT * FROM recording_office_flag_changes").df().set_index(["sample", "flag"])
    sdd = con.execute("SELECT * FROM sibling_deeds").df()
    sdd["rec_date"] = dates(sdd.rec_date)
    sp = con.execute("SELECT bbl, sib_bbl, win_lo, win_hi FROM sibling_pairs").df()
    sp["win_lo"], sp["win_hi"] = dates(sp.win_lo), dates(sp.win_hi)
    probs = []
    # (a) what the first run could see: Manhattan lots through office 1 only, lots elsewhere through offices 2-5 only
    for name, t, lot in (("sibling_deeds", sdd, sdd.bbl), ("followup_sibling_deeds_all", alld, alld.bbl),
                         ("followup_sibling_deeds", sd2, sd2.sib_bbl)):
        if (t.first_report.astype(bool) != ((lot.str[0] == "1") == (t.recorded_office == "1"))).any():
            probs.append("%s.first_report" % name)
    l1 = pd.concat([con.execute("SELECT document_id, bbl FROM %s" % t).df()
                    for t in ("acris_legals_mn_recent", "acris_legals_outer_siblings")]).drop_duplicates()
    e1 = mm[(mm.doc_type == "DEED") & (mm.document_amt >= DEED_MIN)].merge(l1[l1.bbl.isin(set(sp.sib_bbl))], on="document_id")
    if set(zip(e1.document_id, e1.bbl, e1.recorded_office)) != set(zip(sdd.document_id, sdd.bbl, sdd.recorded_office)):
        probs.append("sibling_deeds is not every DEED >= $1M (any office) on a sibling lot")
    # ... which the first run's own cached offices 2-5 pulls confirm for every in-window deed on a sibling outside Manhattan
    jp = sp.merge(sdd.rename(columns={"bbl": "sib_bbl"}), on="sib_bbl")
    jp = jp[(jp.rec_date >= jp.win_lo) & (jp.rec_date <= jp.win_hi)]
    n_outer = 0
    for t, stg in ((jp, "acris_master_outer_deeds"), (sd2, "acris_master_outer_deeds_holdout")):
        seen = {x["document_id"] for _, rows in cached(stg) for x in rows}
        o = t[t.sib_bbl.str[0] != "1"]
        n_outer += len(o)
        if not seen or (o.first_report.astype(bool) != o.document_id.astype(str).isin(seen)).any():
            probs.append("first_report disagrees with the first run's %s pull" % stg)
    # (b) building flags both ways: before = office-1 history and first-run sibling deeds, after = every office
    lnk = fP.b1_linkage_valid.astype(bool)
    hit1, hit0 = in_window(sp, sdd), in_window(sp, sdd[sdd.first_report.astype(bool)])
    if (fP.loc[lnk, "sibling_deed_win"].astype(bool) != fP.loc[lnk, "bbl"].isin(hit1)).any():
        probs.append("features.sibling_deed_win")
    b2P0 = b2_inputs(lgP.merge(hist["office1"], on="document_id"), obsP)
    b2H0 = b2_inputs(lgH.merge(hist["office1"], on="document_id"), obsH)
    P1, P0, H1, H0 = fP.copy(), fP.copy(), fH.copy(), fH.copy()
    P0["sibling_deed_win"] = [(b_ in hit0) if v else None for b_, v in zip(P0.bbl, lnk)]
    for g, rb in ((P0, b2P0), (H0, b2H0)):
        for k_ in ("refi_wall", "refi_wall_mtge_only", "long_hold"):
            g[k_] = [rb[b_][k_] for b_ in g.bbl]
    for g in (P0, P1):
        g["signal_B1"] = [(bool(x) or bool(y)) if v else None for x, y, v in zip(g.sibling_distress_win, g.sibling_deed_win, lnk)]
    for g in (P0, P1, H0, H1):
        g["signal_B2"] = g.refi_wall.astype(bool) | g.long_hold.astype(bool)
    o1 = con.execute("SELECT * FROM features_office1").df()
    ho1 = con.execute("SELECT * FROM holdout_features_office1").df()
    nb = b2_mismatches(o1, b2P0) + b2_mismatches(ho1, b2H0)
    x1 = o1.set_index("bbl").loc[P0.bbl]
    L_ = lnk.values
    aP, b1_0, b2_0 = TRIGGERS["A"][1](P0).astype(bool).values, P0.signal_B1.astype(bool).values, P0.signal_B2.values
    nb += int((x1.sibling_deed_win.values[L_].astype(bool) != P0.sibling_deed_win.values[L_].astype(bool)).sum())
    nb += int((x1.signal_B1.values[L_].astype(bool) != b1_0[L_]).sum())
    nb += int((x1.signal_B.values[L_].astype(bool) != (b1_0 | b2_0)[L_]).sum())
    nb += int((x1.signal_A_and_B.values[L_].astype(bool) != (aP & (b1_0 | b2_0))[L_]).sum())
    nb += int((x1.signal_A_and_B2.values.astype(bool) != (aP & b2_0)).sum())
    hx = ho1.set_index("bbl").loc[H0.bbl]
    nb += int((hx.signal_A_and_B2.values.astype(bool) != (TRIGGERS["A"][1](H0).astype(bool).values & H0.signal_B2.values)).sum())
    F1, F0 = fe.copy(), fe.copy()
    sold_rows = sd2[sd2.side == "sponsor sold"]
    F1["sibling_sale_win"], F1["sibling_sale_by_sponsor_win"] = F1.bbl.isin(in_window(pr, alld)), F1.bbl.isin(set(sold_rows.bbl))
    F0["sibling_sale_win"] = F0.bbl.isin(in_window(pr, alld[alld.first_report.astype(bool)]))
    F0["sibling_sale_by_sponsor_win"] = F0.bbl.isin(set(sold_rows.bbl[sold_rows.first_report.astype(bool)]))
    fx1 = con.execute("SELECT * FROM followup_features_office1").df().set_index("bbl").loc[F0.bbl]
    for k_ in ("sibling_sale_win", "sibling_sale_by_sponsor_win"):
        nb += int((fx1[k_].values.astype(bool) != F0[k_].values).sum())
    if nb:
        probs.append("%d cells of the *_office1 tables differ from the rebuild" % nb)
    # (c) the 2x2 table both ways, for every row of recording_office_fix; any other trigger must be unchanged
    rows7 = []

    def add(sample, tid, label, g0, g1, kind):
        r = {"sample": sample, "trigger_id": tid, "trigger": label}
        for tag, g in (("before", g0), ("after", g1)):
            col = {"H_S": "sibling_sale_win", "H_S_sponsor_sold": "sibling_sale_by_sponsor_win"}.get(tid)
            trig = g[col].astype(bool) if col else TRIGGERS[tid][1](g).astype(bool)
            a_, b_, c_, d_ = counts(g, trig)
            r.update({"a_" + tag: a_, "c_" + tag: c_, "n_sold": a_ + b_, "n_unsold": c_ + d_})
            if tid == "H_S_sponsor_sold" and a_ + c_ < FU_MIN_N:
                r.update({"lift_" + tag: None, "verdict_" + tag: "COUNTS ONLY (fewer than %d triggered)" % FU_MIN_N})
                continue
            s = stats2x2(a_, b_, c_, d_)
            r.update({"lift_" + tag: s["lift"], "lift_ci_lo_" + tag: s["lift_ci_lo"], "lift_ci_hi_" + tag: s["lift_ci_hi"],
                      "fisher_p_" + tag: s["fisher_p"], "verdict_" + tag: verdict(s) if kind == "rule" else
                      "exploratory (no verdict)" if kind == "secondary" else fu_verdict(s, n_vs)})
        r["changed"] = (r["a_before"], r["c_before"]) != (r["a_after"], r["c_after"])
        r["verdict_changed"] = r["verdict_before"] != r["verdict_after"]
        return r

    in_tbl = set(zip(ofx["sample"], ofx.trigger_id))
    for sample, tids, g0, g1 in (("primary", list(TRIGGERS), P0, P1), ("held_out", list(rs.index), H0, H1),
                                 ("follow_up", ["H_S", "H_S_sponsor_sold"], F0, F1)):
        for tid in tids:
            if sample == "follow_up":
                r = add(sample, tid, fs.loc[tid, "trigger"], g0, g1, "followup")
            else:
                sel = lnk if (sample == "primary" and TRIGGERS[tid][0] == "P_link") else pd.Series(True, index=g0.index)
                r = add(sample, tid, cs.loc[tid, "trigger"], g0[sel], g1[sel],
                        "rule" if (sample == "held_out" or tid in PRIMARY) else "secondary")
            if (sample, tid) in in_tbl:
                rows7.append(r)
            elif r["changed"]:
                probs.append("%s %s changed but is not in recording_office_fix" % (sample, tid))
    mine7 = pd.DataFrame(rows7).set_index(["sample", "trigger_id"])
    tb = ofx.set_index(["sample", "trigger_id"])
    if set(mine7.index) != set(tb.index):
        probs.append("recording_office_fix rows")
    mine7 = mine7.loc[[k for k in tb.index if k in mine7.index]]
    for key, r in mine7.iterrows():
        y = tb.loc[key]
        for col in mine7.columns:
            a_, b_ = r[col], y[col]
            if col.startswith(("lift", "fisher")):
                ok = (pd.isna(a_) and pd.isna(b_)) or (not pd.isna(a_) and not pd.isna(b_) and close(a_, b_))
            elif col in ("changed", "verdict_changed"):
                ok = bool(a_) == bool(b_)
            elif col.startswith(("a_", "c_", "n_")):
                ok = int(a_) == int(b_)
            else:
                ok = str(a_) == str(b_)
            if not ok:
                probs.append("%s %s.%s" % (key[0], key[1], col))
    # (d) building-level flag changes behind those rows
    def flips(g0, g1, col, mask):
        b_, a_ = g0.loc[mask, col].astype(bool).values, g1.loc[mask, col].astype(bool).values
        s_ = g1.loc[mask, "cohort"].isin(["SOLD", "SOLD_HOLDOUT"]).values
        return (int((b_ & ~a_ & s_).sum()), int((~b_ & a_ & s_).sum()), int((b_ & ~a_ & ~s_).sum()), int((~b_ & a_ & ~s_).sum()))
    exp_fl = {}
    for sample, g0, g1, cols in (("primary", P0, P1, ["sibling_deed_win", "signal_B1", "refi_wall", "refi_wall_mtge_only", "long_hold", "signal_B2"]),
                                 ("held_out", H0, H1, ["refi_wall", "refi_wall_mtge_only", "long_hold", "signal_B2"]),
                                 ("follow_up", F0, F1, ["sibling_sale_win", "sibling_sale_by_sponsor_win"])):
        for col in cols:
            mask = L_ if col in ("sibling_deed_win", "signal_B1") else np.ones(len(g1), bool)
            exp_fl[(sample, col)] = flips(g0, g1, col, mask)
    if set(exp_fl) != set(ofl.index) or any(tuple(int(v) for v in ofl.loc[k, FLIP_COLS]) != v for k, v in exp_fl.items()):
        probs.append("recording_office_flag_changes")
    # (e) "as first reported" = the first committed results (primary: calibration_stats.csv; held-out: the brief's replication rows)
    sc = git("log", "--diff-filter=A", "--format=%H", "--", "calibration/calibration_stats.csv").stdout.split()
    bc = git("log", "--diff-filter=A", "--format=%H", "--", "calibration/CALIBRATION_BRIEF.md").stdout.split()
    if not (sc and bc):
        probs.append("no committed first results")
    else:
        st0 = pd.read_csv(io.StringIO(git("show", "%s:calibration/calibration_stats.csv" % sc[-1]).stdout)).set_index("trigger_id")
        br0 = git("show", "%s:calibration/CALIBRATION_BRIEF.md" % bc[-1]).stdout
        for (smp_, tid), r in mine7.iterrows():
            if smp_ == "primary":
                x = st0.loc[tid]
                if ((int(x.a_sold_trig), int(x.c_unsold_trig), int(x.n_sold), int(x.n_unsold)) != (r.a_before, r.c_before, r.n_sold, r.n_unsold)
                        or not close(r.lift_before, x.lift) or not close(r.fisher_p_before, x.fisher_p)
                        or (tid in PRIMARY and x.verdict != r.verdict_before)):
                    probs.append("primary %s as first reported differs from %s" % (tid, sc[-1][:7]))
            elif smp_ == "held_out":
                frag = "| %s | %s (%d/%d) | %s (%d/%d) | %sx [%s, %s] | %s | %s |" % (
                    r.trigger, pct(r.a_before / r.n_sold), r.a_before, r.n_sold, pct(r.c_before / r.n_unsold), r.c_before, r.n_unsold,
                    x2(r.lift_before), x2(r.lift_ci_lo_before), x2(r.lift_ci_hi_before), p4(r.fisher_p_before), r.verdict_before)
                if frag not in br0:
                    probs.append("held-out %s as first reported differs from %s" % (tid, bc[-1][:7]))
    # (f) the deliverables quote these numbers
    miss7, cells = [], []
    for (smp_, tid), r in mine7.iterrows():
        rd = {k: (None if not isinstance(v, str) and pd.isna(v) else v) for k, v in r.items()}
        vb, va = ofix_verdict(rd["verdict_before"]), ofix_verdict(rd["verdict_after"])
        sb, sa = ofix_side(rd, "before"), (ofix_side(rd, "after") if rd["changed"] else "unchanged")
        cells += [sb, sa]
        ln = "| %s | %s | %s | %s | %s |" % (OFIX_LABEL[smp_], rd["trigger"], sb, sa,
                                           ("%s (unchanged)" % va) if vb == va else "**%s -> %s**" % (vb, va))
        if ln not in brief:
            miss7.append("brief row %s %s" % (smp_, tid))
    vch = mine7[mine7.verdict_changed.astype(bool)]
    prim = vch[(vch.index.get_level_values(0) == "primary") & ~vch.verdict_before.str.startswith("exploratory")]
    ctrl_fail = con.execute("SELECT count(DISTINCT bbl) FROM (SELECT bbl FROM control_verification_failures UNION ALL "
                            "SELECT bbl FROM control_verification_failures_offices)").fetchone()[0]
    vtxt = ("no control turns out to have sold" if ctrl_fail == 0 else
            "%d of the %s controls turn out to have sold" % (ctrl_fail, "{:,}".format(len(uns) + len(hu))))
    vtxt += ", no sale date moves" if not moved else ", %d sale dates move" % len(moved)
    vtxt += " and no primary verdict changes" if len(prim) == 0 else " and %d primary verdicts change" % len(prim)
    vtxt += (", nor does any other verdict" if not len(vch) else ". %s: %s" % (
        "One other verdict changes" if len(vch) == 1 else "%d verdicts change" % len(vch), "; ".join(
            "the %s row \"%s\" moves from %sx (%s) to %sx (%s)" % (
                {"primary": "primary", "held_out": "held-out", "follow_up": "follow-up"}[k[0]], r.trigger, x2(r.lift_before),
                r.verdict_before, x2(r.lift_after), r.verdict_after) for k, r in vch.iterrows())))
    if vtxt not in brief or html.escape(vtxt) not in report:
        miss7.append("verdict sentence")
    H = mine7.loc[("follow_up", "H_S")]
    new = sd2[~sd2.first_report.astype(bool)].drop_duplicates("document_id")
    if ("Before the recording-office correction below, the same test gave %sx (p = %s, %s); the correction found %d more "
            "in-window sibling deeds (%d of them sponsor purchases), and the decision is the same." % (
                x2(H.lift_before), p4(H.fisher_p_before), H.verdict_before, len(new), int((new.side == "sponsor bought").sum()))) not in brief:
        miss7.append("follow-up sentence")
    if H.verdict_before != H.verdict_after or (
            "The Addendum A test first gave %sx (p = %s) and now gives %sx (p = %s); the decision, %s, is the same." % (
                x2(H.lift_before), p4(H.fisher_p_before), x2(H.lift_after), p4(H.fisher_p_after), H.verdict_after)) not in re.sub(r"\s+", " ", prereg):
        miss7.append("PREREGISTRATION.md note")
    if "<h2>Correction: documents filed under other ACRIS recording offices</h2>" not in report or \
            not all('">%s</td>' % html.escape(c_) in report for c_ in cells):
        miss7.append("html card")
    check("4.7", "recording-office correction recomputed (as first reported and corrected)", not probs and not miss7,
          ("the first run's view (office 1 for Manhattan lots, offices 2-5 elsewhere) is confirmed by its own cached pulls for "
           "the %d in-window sibling-deed rows outside Manhattan; Axis B2 from office-1 history and the sibling-deed flags rebuilt "
           "both ways match; all %d rows of recording_office_fix (counts, lift + CI, p, verdicts) and the %d flag-change counts "
           "recompute, and no trigger outside the table changed; the primary and held-out 'as first reported' values equal the "
           "first committed results (%s); the rows, the verdict sentence (%s, %d of them primary) and the follow-up's "
           "%sx -> %sx appear in the brief, the HTML and PREREGISTRATION.md" % (
               n_outer, len(mine7), len(exp_fl), sc[-1][:7] if sc else "?", plural(len(vch), "verdict change"), len(prim),
               x2(H.lift_before), x2(H.lift_after)))
          if not (probs or miss7) else "; ".join(probs + ["missing: %s" % m for m in miss7])[:600])

    # 4.8 post-hoc sweep (PREREGISTRATION.md Addendum B), re-implemented from the addendum. Component counts are the features
    # checked in 4.1; financing ages and the last deed come from the ACRIS rebuild of 2.6 (every recording office).
    probs, miss8 = [], []
    sg = con.execute("SELECT * FROM sweep_grid ORDER BY grid_order").df()
    sw = con.execute("SELECT * FROM sweep_winners ORDER BY axis").df()

    def sw_frame(f, b2):
        f = f.sort_values("bbl").reset_index(drop=True)
        g = pd.DataFrame({"bbl": f.bbl.to_numpy(), "cohort": f.cohort.to_numpy()})
        for k, col in SW_COMP.items():
            g[k] = f[col].fillna(0).astype(int).to_numpy()
        g["obs"] = dates(f.obs_date)
        for k, src in (("age", "age"), ("age_m", "age_mt"), ("last_deed", "last_deed_date")):
            g[k] = pd.Series([b2[b][src] for b in g.bbl], dtype=object)
        return g, f

    gP, fPs = sw_frame(fP, b2P)
    gH, fHs = sw_frame(fH, b2H)
    grid = sw_cells()
    rules = {c_[2]: c_[4] for c_ in grid}
    rows8, trigs = [], []
    for i, (ax, fam, cid, lab, rule) in enumerate(grid):
        t = np.asarray(rule(gP), dtype=bool)
        a, b, c, d = counts(gP, t)
        st = stats2x2(a, b, c, d)
        st.update(axis=ax, family=fam, cell_id=cid, label=lab, grid_order=i, z=float(sw_z(a, b, c, d)),
                  eligible=(a + c) >= SW_MIN and (b + d) >= SW_MIN)
        rows8.append(st)
        trigs.append(t)
    mine8 = pd.DataFrame(rows8)
    T8 = np.column_stack(trigs).astype(np.int32)
    yP = gP.cohort.isin(["SOLD", "SOLD_HOLDOUT"]).to_numpy()
    Yp = np.random.default_rng(SW_SEED).permuted(np.tile(yP.astype(np.int32), (SW_PERM, 1)), axis=1)
    Ap = Yp @ T8
    n1_, n_, nt_ = int(yP.sum()), len(yP), T8.sum(axis=0)
    Zp = np.abs(sw_z(Ap, n1_ - Ap, nt_ - Ap, (n_ - n1_) - (nt_ - Ap)))
    mine8["p_familywise"] = np.nan
    for ax in ("A", "B2"):
        m_ = ((mine8.axis == ax) & mine8.eligible).to_numpy()
        tmax = Zp[:, m_].max(axis=1)
        mine8.loc[m_, "p_familywise"] = [(1 + int((tmax >= abs(z_) - SW_TIE).sum())) / (SW_PERM + 1) for z_ in mine8.loc[m_, "z"]]
    win8 = {}
    for ax in ("A", "B2"):
        e = mine8[(mine8.axis == ax) & mine8.eligible & (mine8.z > 0)]
        if len(e):
            win8[ax] = e.sort_values(["z", "n_triggered", "grid_order"], ascending=[False, False, True]).iloc[0].cell_id
    mine8["winner"] = mine8.cell_id.isin(set(win8.values()))
    mine8["current_rule"] = [SW_CURRENT[c_][0] if c_ in SW_CURRENT else None for c_ in mine8.cell_id]
    # (a) the grid table
    num8 = ["n_triggered", "a_sold_trig", "b_sold_not", "c_unsold_trig", "d_unsold_not", "sold_rate", "unsold_rate", "lift",
            "lift_ci_lo", "lift_ci_hi", "odds_ratio", "or_ci_lo", "or_ci_hi", "fisher_p", "z", "p_familywise"]
    if list(sg.cell_id) != list(mine8.cell_id) or list(sg.grid_order) != list(mine8.grid_order):
        probs.append("sweep_grid does not hold the addendum's grid in order")
    else:
        for col in ("axis", "family", "label"):
            if list(sg[col]) != list(mine8[col]):
                probs.append("sweep_grid %s" % col)
        for col in ("eligible", "winner"):
            if [bool(x) for x in sg[col]] != [bool(x) for x in mine8[col]]:
                probs.append("sweep_grid %s" % col)
        if [x if isinstance(x, str) else None for x in sg.current_rule] != [x if isinstance(x, str) else None for x in mine8.current_rule]:
            probs.append("sweep_grid current_rule")
        for col in num8:
            bad = [c_ for c_, x, y in zip(mine8.cell_id, sg[col], mine8[col])
                   if not ((pd.isna(x) and pd.isna(y)) or (not pd.isna(x) and not pd.isna(y) and close(x, y)))]
            if bad:
                probs.append("sweep_grid %s differs for %s" % (col, bad[:3]))
    # (b) cells that repeat a pre-registered rule equal it, on both samples
    for cid, (rname, _) in SW_CURRENT.items():
        for g_, f_ in ((gP, fPs), (gH, fHs)):
            col, _, k = rname.partition(" >= ")
            want = (f_[col] >= int(k)).to_numpy() if k else f_[col].astype(bool).to_numpy()
            if (np.asarray(rules[cid](g_), dtype=bool) != want).any():
                probs.append("cell %s differs from %s" % (cid, rname))
    # (c) the winners and their one held-out test
    rowsw = []
    for ax, cid in sorted(win8.items()):
        p_ = mine8.set_index("cell_id").loc[cid]
        a, b, c, d = counts(gH, np.asarray(rules[cid](gH), dtype=bool))
        st = stats2x2(a, b, c, d)
        rowsw.append({"axis": ax, "cell_id": cid, "label": p_.label, "p_a_sold_trig": p_.a_sold_trig, "p_n_sold": p_.n_sold,
                      "p_c_unsold_trig": p_.c_unsold_trig, "p_n_unsold": p_.n_unsold, "p_lift": p_.lift, "p_lift_ci_lo": p_.lift_ci_lo,
                      "p_lift_ci_hi": p_.lift_ci_hi, "p_fisher_p": p_.fisher_p, "p_z": p_.z, "p_familywise": p_.p_familywise,
                      "h_a_sold_trig": a, "h_n_sold": a + b, "h_c_unsold_trig": c, "h_n_unsold": c + d, "h_lift": st["lift"],
                      "h_lift_ci_lo": st["lift_ci_lo"], "h_lift_ci_hi": st["lift_ci_hi"], "h_odds_ratio": st["odds_ratio"],
                      "h_fisher_p": st["fisher_p"], "h_n_triggered": a + c, "verdict": verdict(st),
                      "known_before": SW_CURRENT[cid][1] if cid in SW_CURRENT else None})
    mw8 = pd.DataFrame(rowsw)
    order_ = sorted(range(len(mw8)), key=lambda i: mw8.h_fisher_p[i])
    holm8, run_ = {}, 0.0
    for rank, i in enumerate(order_):
        run_ = max(run_, min(1.0, (len(order_) - rank) * mw8.h_fisher_p[i]))
        holm8[i] = run_
    mw8["h_holm_p"] = [holm8[i] for i in range(len(mw8))]
    if list(sw.columns) != list(mw8.columns) or list(sw.cell_id) != list(mw8.cell_id):
        probs.append("sweep_winners: different winners or columns")
    else:
        for col in mw8.columns:
            for x, y in zip(sw[col], mw8[col]):
                if isinstance(y, str) or isinstance(x, str) or y is None:
                    ok_ = (x if isinstance(x, str) else None) == (y if isinstance(y, str) else None)
                else:
                    ok_ = close(x, y)
                if not ok_:
                    probs.append("sweep_winners %s" % col)
                    break
    R8 = con.execute("SELECT * FROM replication_stats").df().set_index("trigger_id")
    for r in mw8.itertuples():
        if isinstance(r.known_before, str) and (int(R8.loc[r.known_before, "a_sold_trig"]), int(R8.loc[r.known_before, "c_unsold_trig"])) != (
                r.h_a_sold_trig, r.h_c_unsold_trig):
            probs.append("held-out winner %s differs from the replication row %s" % (r.cell_id, r.known_before))
    # (d) sweep_grid.csv is the table, with blank lift / odds ratio / z where no primary building (or every one) triggers
    csv8 = pd.read_csv(os.path.join(HERE, "sweep_grid.csv"))
    exp8 = sg.copy()
    deg = (exp8.n_triggered == 0) | (exp8.n_triggered == exp8.a_sold_trig + exp8.b_sold_not + exp8.c_unsold_trig + exp8.d_unsold_not)
    exp8.loc[deg, SW_BLANK] = np.nan
    if list(csv8.columns) != list(exp8.columns) or len(csv8) != len(exp8):
        probs.append("sweep_grid.csv shape")
    else:
        for col in exp8.columns:
            for x, y in zip(csv8[col], exp8[col]):
                if pd.isna(y) if not isinstance(y, str) else False:
                    ok_ = pd.isna(x)
                elif isinstance(y, (str, bool, np.bool_)):
                    ok_ = str(x) == str(y)
                else:
                    ok_ = not pd.isna(x) and close(x, y)
                if not ok_:
                    probs.append("sweep_grid.csv %s" % col)
                    break
    # (e) the facts the text states
    G = mine8.set_index("cell_id")
    el8 = mine8[mine8.eligible]
    elA8 = el8[el8.axis == "A"]
    A8, B8 = mw8.set_index("axis").loc["A"], mw8.set_index("axis").loc["B2"]
    curve = [(k, G.loc["A2:sum>=%d" % k]) for k in SW_KS]
    lowA = elA8.sort_values(["z", "grid_order"]).iloc[0]
    neg8 = el8[el8.z < 0].sort_values("z").iloc[0]
    bands8 = el8[el8.family.isin(["refi_all", "refi_mtge"])]
    beat8 = bands8[bands8.p_familywise < 0.05]
    lh8, an8, sa8, s38, s28 = G.loc["B2c:15y"], G.loc["B2d:refi AND NOT hold"], G.loc["A5:composite k=3"], G.loc["A2:sum>=3"], G.loc["A4:sources>=2"]
    top8 = el8.sort_values(["lift", "z"], ascending=[False, False]).iloc[0]
    facts = {
        "winners are the sum >= 3 and the 4-10 year wall": (A8.cell_id, B8.cell_id) == ("A2:sum>=3", "B2a:[4,10]"),
        "both held-out verdicts FAIL (KILL)": (mw8.verdict == "FAIL (KILL)").all(),
        "A does not beat the search, B2 does": A8.p_familywise >= 0.05 and B8.p_familywise < 0.05,
        "the sum peaks at 3 (lift and z)": max(curve, key=lambda kr: kr[1].lift)[0] == 3 and max(curve, key=lambda kr: kr[1].z)[0] == 3,
        "no eligible Axis A cell below 1.00x; ECB Class 1 >= 1 lowest": (elA8.z >= 0).all() and (elA8.lift >= 1 - TOL).all() and lowA.name is not None and lowA.cell_id == "A1:E1>=1",
        "long hold is the most negative cell and beats the search": neg8.cell_id == "B2c:15y" and neg8.p_familywise < 0.05,
        "bands that beat the search reach back 10+ years, none ending at 7 or 8": all(int(x.split(",")[1].rstrip("]")) >= 10 for x in beat8.cell_id),
        "refi AND NOT hold has the top lift and ranks below the wall on z": top8.cell_id == "B2d:refi AND NOT hold" and an8.z < B8.p_z,
        "the mirror of long hold outranks the wall on z": -lh8.z > B8.p_z,
        "DOB never fires in the primary sample": int((gP.D > 0).sum()) == 0,
        "at least 2 sources = ECB and HPD C both present (primary)": (rules["A4:sources>=2"](gP) == ((gP.E > 0) & (gP.H > 0)).to_numpy()).all(),
        "signal_A = the sum plus buildings with a Class 1 / DOB filing": sa8.n_triggered > s38.n_triggered and sa8.lift < s38.lift,
    }
    probs += ["text claim fails: %s" % k for k, v in facts.items() if not v]
    # (f) the brief and the HTML quote these numbers
    hold_h = stats2x2(*counts(gH, fHs.sort_values("bbl").long_hold.astype(bool).to_numpy()))
    c1_h = stats2x2(*counts(gH, (fHs.sort_values("bbl").ecb_class1_swo_win >= 1).to_numpy()))
    refi_h = stats2x2(*counts(gH, fHs.sort_values("bbl").refi_wall.astype(bool).to_numpy()))
    mir_p = (lh8.b_sold_not / lh8.n_sold) / (lh8.d_unsold_not / lh8.n_unsold)
    mir_h = (hold_h["b_sold_not"] / hold_h["n_sold"]) / (hold_h["d_unsold_not"] / hold_h["n_unsold"])
    dob8 = con.execute("SELECT count(*), min(signal_date), max(signal_date) FROM viol_dob_haz_mn").fetchone()
    n_cur8 = int(mine8.current_rule.notna().sum())
    parts = ["%sx at %d%s" % (x2(r.lift), k, " filing" if i == 0 else "") for i, (k, r) in enumerate(curve)]
    curve_txt = ", ".join(parts[:-1]) + " and " + parts[-1]
    win_rows = ["| %s | %s | %d/%d vs %d/%d, %sx [%s, %s], p %s, family-wise p %s | %d/%d vs %d/%d, %sx [%s, %s], p %s, Holm p %s | **%s** |" % (
        SW_AXIS[w.axis], w.label, w.p_a_sold_trig, w.p_n_sold, w.p_c_unsold_trig, w.p_n_unsold, x2(w.p_lift), x2(w.p_lift_ci_lo),
        x2(w.p_lift_ci_hi), p4(w.p_fisher_p), p4(w.p_familywise), w.h_a_sold_trig, w.h_n_sold, w.h_c_unsold_trig, w.h_n_unsold,
        x2(w.h_lift), x2(w.h_lift_ci_lo), x2(w.h_lift_ci_hi), p4(w.h_fisher_p), p4(w.h_holm_p), w.verdict) for w in mw8.itertuples()]
    shown = sw_shown(mine8)
    cell_rows = ["| %s | %s | %d/%d vs %d/%d | %sx [%s, %s] | %s | %s |" % (
        SW_AXIS[r["axis"]], sw_label(r), r["a_sold_trig"], r["n_sold"], r["c_unsold_trig"], r["n_unsold"], x2(r["lift"]),
        x2(r["lift_ci_lo"]), x2(r["lift_ci_hi"]), p4(r["fisher_p"]), p4(r["p_familywise"])) for _, r in shown.iterrows()]
    sentences = [
        "of %d rules tried on the primary sample (%d of them the pre-registered ones), the strongest for each axis is one the "
        "pre-registration already used: %s (the sum part of `signal_A`) for Axis A and %s (the refinancing wall) for Axis B2. On "
        "the held-out sales they read %sx and %sx, so both FAIL (KILL) under the kill-test rule, and the Axis A peak at 3 filings "
        "does not beat the search (family-wise p %s)." % (len(mine8), n_cur8, A8.label, B8.label, x2(A8.h_lift), x2(B8.h_lift),
                                                         p4(A8.p_familywise)),
        "The refinancing wall without long hold reads %sx on the primary sample and is untested" % x2(an8.lift),
        "It tried %d rules on the primary sample, %d of them the pre-registered ones. Axis A, %d rules:" % (
            len(mine8), n_cur8, int((mine8.axis == "A").sum())),
        "Axis B2, %d rules:" % int((mine8.axis == "B2").sum()),
        "The strongest positive rule per axis was then tested once on the %d held-out sales." % A8.h_n_sold,
        "the sum ECB + DOB hazardous + HPD Class C reads %s. Three is the peak, but the peak does not beat the search: "
        "family-wise p %s, so about 1 in %d label shuffles produce an Axis A rule at least this strong. On the held-out sales it "
        "reads %sx (p %s), below the 1.5x floor. It is the existing `%s` row, so this held-out number was in the brief before "
        "the sweep." % (curve_txt, p4(A8.p_familywise), int(round(1 / A8.p_familywise)), x2(A8.h_lift), p4(A8.h_fisher_p), A8.known_before),
        "no Axis A rule points the wrong way; the lowest is %s at %sx (%d/%d vs %d/%d). What association there is sits in HPD "
        "Class C (%sx at 1 filing, %sx at 5); ECB filings of any class read %sx at 1. The Class 1 / stop-work prong of `signal_A` "
        "adds %d buildings (%d sales, %d controls) to the sum, which is why `signal_A` (%sx) reads below the sum alone (%sx). On "
        "the held-out sales ECB Class 1 / stop work >= 1 read %sx (replication above), so it stays a lead to test." % (
            lowA.label, x2(lowA.lift), lowA.a_sold_trig, lowA.n_sold, lowA.c_unsold_trig, lowA.n_unsold, x2(G.loc["A1:H>=1"].lift),
            x2(G.loc["A1:H>=5"].lift), x2(G.loc["A1:E>=1"].lift), sa8.n_triggered - s38.n_triggered, sa8.a_sold_trig - s38.a_sold_trig,
            sa8.c_unsold_trig - s38.c_unsold_trig, x2(sa8.lift), x2(s38.lift), x2(c1_h["lift"])),
        "DOB hazardous-type violations are rare (%s in Manhattan from %s to %s) and none of the %d primary buildings had one in "
        "its window. ECB x HPD Class C, i.e. filings from both, reads %sx on %d buildings (with DOB absent, the buildings of the "
        "\"at least 2 sources\" rule), below the sum's %sx." % (
            "{:,}".format(dob8[0]), D(dob8[1]), D(dob8[2]), len(gP), x2(s28.lift), s28.n_triggered, x2(s38.lift)),
        "and it beats the search (family-wise p %s). %d of the %d refinancing bands do; each of them reaches back 10 or 12 years, "
        "and no band ending at 7 or 8 years does. On the held-out sales the wall reads %sx (p %s): a real but modest association, "
        "below the 1.5x floor. It is the existing `%s` row" % (
            p4(B8.p_familywise), len(beat8), len(bands8), x2(B8.h_lift), p4(B8.h_fisher_p), B8.known_before),
        "no $1M+ deed in the 15 years before reads %sx (%d/%d vs %d/%d, family-wise p %s), and %sx on the held-out sales "
        "(replication above). Its mirror image, a $1M+ deed within the 15 years before, reads %sx (%d/%d vs %d/%d), as strong as "
        "the refinancing wall on the primary sample (z %.2f against %.2f). The mirror was not a rule of its own in the grid, so "
        "it was not tested; from the held-out counts already above (%d/%d vs %d/%d for long hold) it reads %sx there, below the "
        "1.5x floor." % (
            x2(lh8.lift), lh8.a_sold_trig, lh8.n_sold, lh8.c_unsold_trig, lh8.n_unsold, p4(lh8.p_familywise), x2(hold_h["lift"]),
            x2(mir_p), lh8.b_sold_not, lh8.n_sold, lh8.d_unsold_not, lh8.n_unsold, -lh8.z, B8.p_z, hold_h["a_sold_trig"],
            hold_h["n_sold"], hold_h["c_unsold_trig"], hold_h["n_unsold"], x2(mir_h)),
        "B2 as registered (refinancing OR long hold) reads %sx because it joins a positive and a negative piece. The refinancing "
        "wall without long hold (refinancing 4-10 years ago AND a $1M+ deed within 15 years) reads %sx (%d/%d vs %d/%d, "
        "family-wise p %s), the highest lift of any eligible rule. It ranks below the wall on z (%.2f against %.2f), so it was "
        "not the pick and was not tested. Both of its parts have already been read on the held-out sales (%sx and %sx)" % (
            x2(G.loc["B2d:refi OR hold"].lift), x2(an8.lift), an8.a_sold_trig, an8.n_sold, an8.c_unsold_trig, an8.n_unsold,
            p4(an8.p_familywise), an8.z, B8.p_z, x2(refi_h["lift"]), x2(hold_h["lift"])),
        "for the %d rules that no primary building triggers, their lift, odds ratio and z are left blank there." % int(deg.sum()),
    ]
    miss8 += ["brief: " + x[:70] for x in win_rows + cell_rows + sentences if x not in brief]
    html_cells = []
    for w in mw8.itertuples():
        html_cells += [w.label, "%d/%d vs %d/%d, %sx [%s, %s], p %s, family-wise p %s" % (
            w.p_a_sold_trig, w.p_n_sold, w.p_c_unsold_trig, w.p_n_unsold, x2(w.p_lift), x2(w.p_lift_ci_lo), x2(w.p_lift_ci_hi),
            p4(w.p_fisher_p), p4(w.p_familywise)), "%d/%d vs %d/%d, %sx [%s, %s], p %s, Holm p %s" % (
            w.h_a_sold_trig, w.h_n_sold, w.h_c_unsold_trig, w.h_n_unsold, x2(w.h_lift), x2(w.h_lift_ci_lo), x2(w.h_lift_ci_hi),
            p4(w.h_fisher_p), p4(w.h_holm_p))]
    for _, r in shown.iterrows():
        html_cells += [sw_label(r).replace("`", ""), "%d/%d vs %d/%d" % (r["a_sold_trig"], r["n_sold"], r["c_unsold_trig"], r["n_unsold"]),
                       "%sx [%s, %s]" % (x2(r["lift"]), x2(r["lift_ci_lo"]), x2(r["lift_ci_hi"])), p4(r["fisher_p"]), p4(r["p_familywise"])]
    miss8 += ["html cell " + c_ for c_ in html_cells if '">%s</td>' % html.escape(c_) not in report]
    html_txt = ("Long hold does (%sx, family-wise p %s); its mirror, a $1M+ deed within 15 years, reads %sx on the primary sample "
                "and %sx on the held-out counts. The refinancing wall without long hold reads %sx (%d/%d vs %d/%d) and is "
                "untested." % (x2(lh8.lift), p4(lh8.p_familywise), x2(mir_p), x2(mir_h), x2(an8.lift), an8.a_sold_trig, an8.n_sold,
                               an8.c_unsold_trig, an8.n_unsold))
    if "<h2>Post-hoc sweep of cut points, signs and combining rules</h2>" not in report or html.escape(html_txt) not in report:
        miss8.append("html card text")
    check("4.8", "post-hoc sweep recomputed (75 cells, 10,000 shuffles, one held-out test per axis)", not probs and not miss8,
          ("all %d cells of sweep_grid (counts, lift + CI, odds ratio + CI, Fisher p, z, labels, eligibility) recompute from the "
           "features checked in 4.1 and the ACRIS rebuild of 2.6; the %d cells that repeat a pre-registered rule equal it on both "
           "samples; the family-wise p of all %d eligible cells recomputes from %s label shuffles (maxT per axis); the winners "
           "(%s) and their one held-out test (counts, lift + CI, p, verdict, Holm, known row) recompute and match the "
           "replication rows they repeat; sweep_grid.csv is the table with %d all-zero cells blanked; the %d claims the text "
           "makes hold, and the brief and the HTML quote these numbers" % (
               len(mine8), len(SW_CURRENT), int(mine8.eligible.sum()), "{:,}".format(SW_PERM),
               "; ".join("%s %s, %sx held out, %s" % (w.axis, w.cell_id, x2(w.h_lift), w.verdict) for w in mw8.itertuples()),
               int(deg.sum()), len(facts)))
          if not (probs or miss8) else "; ".join(probs + ["missing: %s" % m for m in miss8])[:700])

    # ================================================================ 5. CRM handoff file
    tbl = con.execute("SELECT * FROM crm_handoff").df()
    same = list(tbl.columns) == list(crm.columns) and len(tbl) == len(crm) and \
        (tbl.astype(str).values == crm.astype(str).values).all()
    live = crm[crm.row_type == "live_watchlist"]
    ok = same and len(h) == len(pool) and set(h.bbl) == set(pool.bbl) and len(live) == 30 and not crm.bbl.duplicated().any() \
        and crm.bbl.str.fullmatch(r"1\d{9}").all()
    check("5.1", "CRM handoff rows", ok,
          "crm_handoff.csv = table crm_handoff: %d rows x %d columns; %d historical (every eligible sale in the frame, once) + "
          "%d live; BBLs unique and 10-digit" % (len(crm), len(crm.columns), len(h), len(live)))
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
    numbers_brief = ["all %d eligible sales in the frame (%d flagged by Axis A, %d not) plus the %d live-watchlist" % (
        len(h), n_flag, len(h) - n_flag, len(live))]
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
