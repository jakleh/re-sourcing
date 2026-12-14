"""Stage 4 - calibration statistics and the pre-registered kill-test (see PREREGISTRATION.md).

Every number here is recomputed independently by verify_calibration.py from the `features` table.
"""
import math

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact
from scipy.stats.contingency import odds_ratio as sc_odds_ratio

from common import BASE_RATE, Stage

PASS_LIFT, WEAK_LIFT, ALPHA, MIN_TRIGGERED = 2.5, 1.5, 0.05, 10
Z = 1.959963984540054

PRIMARY = [
    ("A", "Axis A: Building Distress", "P_all", "signal_A",
     "dob_hazardous_count_win >= 1 OR severe_total_win >= 3, in [T0-545d, T0-180d]"),
    ("B1", "Axis B1: Sponsor Cross-Portfolio Spillover", "P_link", "signal_B1",
     "any non-mega sibling with its own Axis A trigger OR an arm's-length deed >= $1M in the subject's window"),
    ("B2", "Axis B2: ACRIS Mortgage/Hold Pressure", "P_all", "signal_B2",
     "last financing event (MTGE/M&CON/AGMT >= $1M) 4-10 years before T0-180d OR no deed >= $1M in the prior 15 years"),
    ("A_AND_B", "A + B Combined (B = B1 OR B2)", "P_link", "signal_A_and_B", "signal_A AND (signal_B1 OR signal_B2)"),
]
SECONDARY = [
    ("A_c1", "A component: ECB Class-1 / Stop Work >= 1", "P_all", "ecb_class1_swo_win", ">= 1"),
    ("A_sev3", "A component: ECB + DOB-hazard + HPD-C >= 3", "P_all", "severe_total_win", ">= 3"),
    ("A_hpdc1", "A component: HPD Class C >= 1", "P_all", "hpd_class_c_win", ">= 1"),
    ("B1_distress", "B1 component: sibling distress", "P_link", "sibling_distress_win", "flag"),
    ("B1_deed", "B1 component: sibling deed >= $1M", "P_link", "sibling_deed_win", "flag"),
    ("B2_refi", "B2 component: refinancing wall (4-10 yr financing vintage)", "P_all", "refi_wall", "flag"),
    ("B2_refi_mtge", "B2 variant: refinancing wall, MTGE-only (spec wording)", "P_all", "refi_wall_mtge_only", "flag"),
    ("B2_hold", "B2 component: long hold (no deed >= $1M in 15 yrs)", "P_all", "long_hold", "flag"),
    ("A_AND_B2", "A AND B2 on all buildings", "P_all", "signal_A_and_B2", "flag"),
]


def two_by_two(f, col, rule):
    v = f[col]
    if rule == ">= 1":
        trig = v.fillna(0).astype(float) >= 1
    elif rule == ">= 3":
        trig = v.fillna(0).astype(float) >= 3
    else:
        trig = v.astype(bool)
    s = f["cohort"] == "SOLD"
    a = int((trig & s).sum()); b = int((~trig & s).sum())
    c = int((trig & ~s).sum()); d = int((~trig & ~s).sum())
    return a, b, c, d


def table_stats(a, b, c, d, pi=BASE_RATE):
    n1, n0 = a + b, c + d
    r1, r0 = a / n1, c / n0
    corrected = min(a, b, c, d) == 0
    aa, bb, cc, dd = (a + .5, b + .5, c + .5, d + .5) if corrected else (a, b, c, d)
    lift = (aa / (aa + bb)) / (cc / (cc + dd))
    se_l = math.sqrt(1 / aa - 1 / (aa + bb) + 1 / cc - 1 / (cc + dd))
    orr = (aa * dd) / (bb * cc)
    se_o = math.sqrt(1 / aa + 1 / bb + 1 / cc + 1 / dd)
    p = float(fisher_exact([[a, b], [c, d]], alternative="two-sided").pvalue)
    ex = sc_odds_ratio(np.array([[a, b], [c, d]]), kind="conditional").confidence_interval(0.95)
    den1 = r1 * pi + r0 * (1 - pi)
    den0 = (1 - r1) * pi + (1 - r0) * (1 - pi)
    out = {
        "a_sold_trig": a, "b_sold_not": b, "c_unsold_trig": c, "d_unsold_not": d, "n_sold": n1, "n_unsold": n0,
        "n_triggered": a + c, "sold_rate": r1, "unsold_rate": r0, "haldane_corrected": corrected,
        "lift": lift, "lift_ci_lo": math.exp(math.log(lift) - Z * se_l), "lift_ci_hi": math.exp(math.log(lift) + Z * se_l),
        "odds_ratio": orr, "or_ci_lo": math.exp(math.log(orr) - Z * se_o), "or_ci_hi": math.exp(math.log(orr) + Z * se_o),
        "or_exact_ci_lo": float(ex.low), "or_exact_ci_hi": float(ex.high), "fisher_p": p,
        "p_sale_given_trigger": (r1 * pi / den1) if den1 > 0 else None,
        "p_sale_given_no_trigger": ((1 - r1) * pi / den0) if den0 > 0 else None,
        "max_attainable_lift": (1 / r0) if r0 > 0 else None,
    }
    out["prob_multiple_vs_base"] = None if out["p_sale_given_trigger"] is None else out["p_sale_given_trigger"] / pi
    return out


def verdict(s):
    if s["lift"] < WEAK_LIFT:
        return "FAIL (KILL)"
    if s["lift"] >= PASS_LIFT and s["fisher_p"] < ALPHA and s["n_triggered"] >= MIN_TRIGGERED:
        return "PASS"
    return "WEAK / MIXED"


def holm(ps):
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adj, running = [0.0] * m, 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * ps[i]))
        adj[i] = running
    return adj


def mh_odds_ratio(f, col, strata_col):
    num = den = 0.0
    for _, g in f.groupby(strata_col):
        a, b, c, d = two_by_two(g, col, "flag")
        n = a + b + c + d
        if n:
            num += a * d / n
            den += b * c / n
    return num / den if den else None


def compute(con):
    f = con.execute("SELECT * FROM features").df()
    pops = {"P_all": f, "P_link": f[f["b1_linkage_valid"].astype(bool)]}
    rows = []
    for tier, specs in (("primary", PRIMARY), ("secondary", SECONDARY)):
        for tid, label, pop, col, rule in specs:
            g = pops[pop]
            a, b, c, d = two_by_two(g, col, "flag" if tier == "primary" else rule)
            s = table_stats(a, b, c, d)
            s.update({"trigger_id": tid, "trigger": label, "tier": tier, "population": pop, "feature_col": col,
                      "rule": rule, "verdict": verdict(s) if tier == "primary" else "exploratory (no verdict)"})
            rows.append(s)
    st = pd.DataFrame(rows)
    prim = st.tier == "primary"
    st.loc[prim, "holm_p"] = holm(list(st.loc[prim, "fisher_p"]))
    # size-adjusted (Mantel-Haenszel) OR for A, strata = building-size terciles of the SOLD cohort
    cuts = dict(con.execute("SELECT k, v FROM design_params_ctrl").fetchall())
    c1, c2 = float(cuts["size_tercile_cut1"]), float(cuts["size_tercile_cut2"])
    f = f.merge(con.execute("SELECT bbl, bldgarea FROM cohort").df(), on="bbl")
    f["size_band"] = np.where(f.bldgarea <= c1, "S", np.where(f.bldgarea <= c2, "M", "L"))
    st["mh_or_size_adjusted"] = None
    st.loc[st.trigger_id == "A", "mh_or_size_adjusted"] = mh_odds_ratio(f, "signal_A", "size_band")
    return st


def calibration_stats(con, run_id):
    with Stage(con, run_id, "calibration_stats") as stg:
        st = compute(con)
        con.execute("CREATE OR REPLACE TABLE calibration_stats AS SELECT * FROM st")
        p = st[st.tier == "primary"]
        stg.set(records_in=int(con.execute("SELECT count(*) FROM features").fetchone()[0]), records_out=len(st),
                match_rate_pct=None, null_rate_pct=None,
                notes="; ".join("%s: lift %.2f, OR %.2f, p %.4f, %s" % (r.trigger_id, r.lift, r.odds_ratio, r.fisher_p, r.verdict)
                                for r in p.itertuples()))
    return st
