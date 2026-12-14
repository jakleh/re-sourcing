"""Stage 9 - post-hoc sweep of cut points, signs and combining rules (PREREGISTRATION.md Addendum B).

The primary sample (150 SOLD / 200 UNSOLD) selects; the held-out sample tests one winner per axis, once. No new data:
every input is already in calibration.duckdb. A permutation test (single-step maxT, Westfall-Young) corrects each
cell for the search, so a cell that looks strong only because many cells were tried does not pass as a signal.
The pre-registered verdicts are not touched.
"""
from datetime import timedelta

import numpy as np
import pandas as pd

from common import ARMS_LENGTH_MIN, FIN_TYPES, Stage
from stage3_features import master_history
from stage4_stats import table_stats, verdict

KS = (1, 2, 3, 5, 10)
COMPOSITE_KS = (2, 3, 5, 10)
BAND_LO, BAND_HI = (2, 3, 4, 5), (7, 8, 10, 12)
HOLD_YEARS = (3, 5, 10, 15)
N_PERM, SEED, MIN_CELL, TIE_TOL = 10_000, 42, 10, 1e-9
SOLD_LABELS = ("SOLD", "SOLD_HOLDOUT")
# cells that equal a pre-registered rule (checked on the primary sample when the stage runs)
CURRENT = {"A1:E1>=1": "ecb_class1_swo_win >= 1", "A1:H>=1": "hpd_class_c_win >= 1", "A2:sum>=3": "severe_total_win >= 3",
           "A5:composite k=3": "signal_A", "B2a:[4,10]": "refi_wall", "B2b:[4,10]": "refi_wall_mtge_only",
           "B2c:15y": "long_hold", "B2d:refi OR hold": "signal_B2"}
# held-out replication rows already in the brief before Addendum B
KNOWN = {"A1:E1>=1": "A_c1", "A1:H>=1": "A_hpdc1", "A2:sum>=3": "A_sev3", "A5:composite k=3": "A", "B2a:[4,10]": "B2_refi",
         "B2b:[4,10]": "B2_refi_mtge", "B2c:15y": "B2_hold", "B2d:refi OR hold": "B2"}


def _no_deed(g, h):
    """No DEED of $1M+ recorded in the h years before obs (none on record counts as none)."""
    days = round(h * 365.25)
    return np.array([ld is None or ld <= o - timedelta(days=days) for ld, o in zip(g["last_deed"], g["obs"])], dtype=bool)


def _refi(g, col, lo, hi):
    v = g[col].astype(float)
    return ((v >= lo) & (v <= hi)).to_numpy(dtype=bool)


def cells():
    """The pre-registered grid, in grid order: (axis, family, cell_id, label, rule)."""
    out = []
    names = {"E": "ECB, any severity", "E1": "ECB Class 1 / stop work", "D": "DOB hazardous", "H": "HPD Class C"}
    for s, name in names.items():
        for k in KS:
            out.append(("A", "single", "A1:%s>=%d" % (s, k), "%s >= %d" % (name, k),
                        lambda g, s=s, k=k: g[s].to_numpy() >= k))
    for k in KS:
        out.append(("A", "sum_all", "A2:sum>=%d" % k, "ECB + DOB hazardous + HPD C >= %d" % k,
                    lambda g, k=k: (g["E"] + g["D"] + g["H"]).to_numpy() >= k))
    for k in KS:
        out.append(("A", "sum_severe", "A3:severe>=%d" % k, "ECB Class 1 + DOB hazardous + HPD C >= %d" % k,
                    lambda g, k=k: (g["E1"] + g["D"] + g["H"]).to_numpy() >= k))
    for m in (2, 3):
        out.append(("A", "breadth", "A4:sources>=%d" % m, "filings from at least %d of ECB, DOB hazardous, HPD C" % m,
                    lambda g, m=m: ((g["E"] >= 1).astype(int) + (g["D"] >= 1).astype(int) + (g["H"] >= 1).astype(int)).to_numpy() >= m))
    for k in COMPOSITE_KS:
        out.append(("A", "composite", "A5:composite k=%d" % k, "ECB Class 1 + DOB hazardous >= 1, or all filings >= %d" % k,
                    lambda g, k=k: (((g["E1"] + g["D"]) >= 1) | ((g["E"] + g["D"] + g["H"]) >= k)).to_numpy()))
    for fam, col, typ in (("B2a", "age", "any financing"), ("B2b", "age_m", "MTGE only")):
        for lo in BAND_LO:
            for hi in BAND_HI:
                out.append(("B2", "refi_all" if col == "age" else "refi_mtge", "%s:[%d,%d]" % (fam, lo, hi),
                            "last %s %d-%d years before" % (typ, lo, hi), lambda g, col=col, lo=lo, hi=hi: _refi(g, col, lo, hi)))
    for h in HOLD_YEARS:
        out.append(("B2", "hold", "B2c:%dy" % h, "no deed of $1M+ in the %d years before" % h, lambda g, h=h: _no_deed(g, h)))
    out += [("B2", "combo", "B2d:refi OR hold", "refi 4-10 y OR no deed in 15 y",
             lambda g: _refi(g, "age", 4, 10) | _no_deed(g, 15)),
            ("B2", "combo", "B2d:refi AND hold", "refi 4-10 y AND no deed in 15 y",
             lambda g: _refi(g, "age", 4, 10) & _no_deed(g, 15)),
            ("B2", "combo", "B2d:refi AND NOT hold", "refi 4-10 y AND a deed within 15 y",
             lambda g: _refi(g, "age", 4, 10) & ~_no_deed(g, 15))]
    return out


def inputs(con, f, legals_table):
    """Per building: the four Axis A counts, and the B2 inputs recomputed from its ACRIS history (every office)."""
    f = f.sort_values("bbl").reset_index(drop=True)
    g = pd.DataFrame({"bbl": f["bbl"].to_numpy(), "cohort": f["cohort"].to_numpy()})
    for k, c in (("E", "dob_ecb_count_win"), ("E1", "ecb_class1_swo_win"), ("D", "dob_haz_viol_win"), ("H", "hpd_class_c_win")):
        g[k] = f[c].fillna(0).astype(int).to_numpy()
    g["obs"] = pd.to_datetime(f["obs_date"]).dt.date.to_numpy()
    lg = con.execute("SELECT DISTINCT document_id, bbl FROM %s" % legals_table).df()
    hist = lg.merge(master_history(con, "acris_master_all"), on="document_id")
    hist = hist[(hist.document_amt >= ARMS_LENGTH_MIN) & hist.rec_date.notna()]
    by = dict(tuple(hist.groupby("bbl")))
    age, age_m, last = [], [], []
    for b, o in zip(g["bbl"], g["obs"]):
        h = by.get(b)
        h = h[h.rec_date <= o] if h is not None else hist.iloc[0:0]
        fin, mt, dd = (h.rec_date[sel] for sel in (h.doc_type.isin(FIN_TYPES), h.doc_type == "MTGE", h.doc_type == "DEED"))
        age.append((o - max(fin)).days / 365.25 if len(fin) else np.nan)
        age_m.append((o - max(mt)).days / 365.25 if len(mt) else np.nan)
        last.append(max(dd) if len(dd) else None)
    g["age"], g["age_m"], g["last_deed"] = age, age_m, last
    return g


def woolf_z(a, b, c, d):
    """z = ln(OR) / SE(ln OR), Haldane-Anscombe +0.5 on every cell of a table with a zero cell; vectorized."""
    a, b, c, d = (np.asarray(x, dtype=float) for x in (a, b, c, d))
    corr = 0.5 * (np.minimum(np.minimum(a, b), np.minimum(c, d)) == 0)
    A, B, C, D = a + corr, b + corr, c + corr, d + corr
    return np.log(A * D / (B * C)) / np.sqrt(1 / A + 1 / B + 1 / C + 1 / D)


def counts(t, y):
    return int((t & y).sum()), int((~t & y).sum()), int((t & ~y).sum()), int((~t & ~y).sum())


def evaluate(g, grid):
    """Every cell on one sample: the 2x2 table and its statistics."""
    y = g["cohort"].isin(SOLD_LABELS).to_numpy()
    rows, trig = [], []
    for order, (axis, fam, cid, label, rule) in enumerate(grid):
        t = np.asarray(rule(g), dtype=bool)
        a, b, c, d = counts(t, y)
        s = table_stats(a, b, c, d)
        rows.append({"axis": axis, "family": fam, "cell_id": cid, "label": label, "grid_order": order, "n_triggered": a + c,
                     "a_sold_trig": a, "b_sold_not": b, "c_unsold_trig": c, "d_unsold_not": d, "sold_rate": s["sold_rate"],
                     "unsold_rate": s["unsold_rate"], "lift": s["lift"], "lift_ci_lo": s["lift_ci_lo"], "lift_ci_hi": s["lift_ci_hi"],
                     "odds_ratio": s["odds_ratio"], "or_ci_lo": s["or_ci_lo"], "or_ci_hi": s["or_ci_hi"], "fisher_p": s["fisher_p"],
                     "z": float(woolf_z(a, b, c, d)), "eligible": (a + c) >= MIN_CELL and (b + d) >= MIN_CELL})
        trig.append(t)
    return pd.DataFrame(rows), np.column_stack(trig), y


def familywise(y, trig, z_obs):
    """Single-step maxT: for each cell, the share of label permutations whose largest |z| reaches the cell's |z|."""
    rng = np.random.default_rng(SEED)
    Y = rng.permuted(np.tile(y.astype(np.int32), (N_PERM, 1)), axis=1)
    a = Y @ trig.astype(np.int32)
    n1, n, nt = int(y.sum()), len(y), trig.sum(axis=0)
    tmax = np.abs(woolf_z(a, n1 - a, nt - a, (n - n1) - (nt - a))).max(axis=1)
    return np.array([(1 + int((tmax >= abs(z) - TIE_TOL).sum())) / (N_PERM + 1) for z in z_obs])


def select(grid_df):
    """Per axis, the eligible cell with the largest positive z (ties: more triggered, then grid order)."""
    out = {}
    for ax in ("A", "B2"):
        e = grid_df[(grid_df.axis == ax) & grid_df.eligible & (grid_df.z > 0)]
        if len(e):
            out[ax] = e.sort_values(["z", "n_triggered", "grid_order"], ascending=[False, False, True]).iloc[0]["cell_id"]
    return out


def run_grid(g):
    """The primary-sample part: grid statistics, family-wise p per axis, winners. Labels come from g['cohort']."""
    grid = cells()
    df, trig, y = evaluate(g, grid)
    df["p_familywise"] = np.nan
    for ax in ("A", "B2"):
        m = ((df.axis == ax) & df.eligible).to_numpy()
        df.loc[m, "p_familywise"] = familywise(y, trig[:, m], df.loc[m, "z"].to_numpy())
    win = select(df)
    df["winner"] = df.cell_id.isin(set(win.values()))
    return df, win


def sweep(con, run_id):
    with Stage(con, run_id, "threshold_sweep") as st:
        f = con.execute("SELECT * FROM features").df()
        g = inputs(con, f, "cohort_legals_full")
        rule = {c[2]: c[4] for c in cells()}
        fs = f.sort_values("bbl").reset_index(drop=True)
        want = {"A1:E1>=1": fs.ecb_class1_swo_win >= 1, "A1:H>=1": fs.hpd_class_c_win >= 1, "A2:sum>=3": fs.severe_total_win >= 3,
                "A5:composite k=3": fs.signal_A, "B2a:[4,10]": fs.refi_wall, "B2b:[4,10]": fs.refi_wall_mtge_only,
                "B2c:15y": fs.long_hold, "B2d:refi OR hold": fs.signal_B2}
        bad = [cid for cid, w in want.items() if (np.asarray(rule[cid](g), dtype=bool) != w.astype(bool).to_numpy()).any()]
        if bad:
            raise RuntimeError("sweep cells differ from the pre-registered rules they should equal: %s" % bad)
        df, win = run_grid(g)
        df["current_rule"] = df.cell_id.map(CURRENT)

        # held-out: only each winner's rule is computed
        h = con.execute("SELECT * FROM holdout_features").df()
        gh = inputs(con, h, "holdout_legals_full")
        yh = gh["cohort"].isin(SOLD_LABELS).to_numpy()
        rows = []
        for ax, cid in sorted(win.items()):
            p = df[df.cell_id == cid].iloc[0]
            a, b, c, d = counts(np.asarray(rule[cid](gh), dtype=bool), yh)
            s = table_stats(a, b, c, d)
            rows.append({"axis": ax, "cell_id": cid, "label": p.label, "p_a_sold_trig": int(p.a_sold_trig),
                         "p_n_sold": int(p.a_sold_trig + p.b_sold_not), "p_c_unsold_trig": int(p.c_unsold_trig),
                         "p_n_unsold": int(p.c_unsold_trig + p.d_unsold_not), "p_lift": p.lift, "p_lift_ci_lo": p.lift_ci_lo,
                         "p_lift_ci_hi": p.lift_ci_hi, "p_fisher_p": p.fisher_p, "p_z": p.z, "p_familywise": p.p_familywise,
                         "h_a_sold_trig": a, "h_n_sold": a + b, "h_c_unsold_trig": c, "h_n_unsold": c + d, "h_lift": s["lift"],
                         "h_lift_ci_lo": s["lift_ci_lo"], "h_lift_ci_hi": s["lift_ci_hi"], "h_odds_ratio": s["odds_ratio"],
                         "h_fisher_p": s["fisher_p"], "h_n_triggered": a + c, "verdict": verdict(s), "known_before": KNOWN.get(cid)})
        wt = pd.DataFrame(rows)
        if len(wt):
            ps = wt.h_fisher_p.to_numpy()
            order = np.argsort(ps, kind="stable")
            holm, run = np.empty(len(ps)), 0.0
            for rank, i in enumerate(order):
                run = max(run, min(1.0, (len(ps) - rank) * ps[i]))
                holm[i] = run
            wt["h_holm_p"] = holm
        con.execute("CREATE OR REPLACE TABLE sweep_grid AS SELECT * FROM df")
        con.execute("CREATE OR REPLACE TABLE sweep_winners AS SELECT * FROM wt")
        st.set(records_in=len(g) + len(gh), records_out=len(df), match_rate_pct=None, null_rate_pct=None,
               notes="%d cells on the primary sample (%d eligible); %s." % (
                   len(df), int(df.eligible.sum()), "; ".join(
                       "%s winner %s: primary %.2fx (family-wise p %.4f), held-out %.2fx p %.4f, %s" % (
                           r.axis, r.cell_id, r.p_lift, r.p_familywise, r.h_lift, r.h_fisher_p, r.verdict) for r in wt.itertuples())
                   or "no winner"))
