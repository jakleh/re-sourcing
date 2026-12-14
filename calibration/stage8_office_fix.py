"""Stage 8 - recording-office correction (2026-12-14): every statistic the correction touches, as first reported and
as corrected.

ACRIS Master's recorded_borough is the office a document was recorded in, not the property's borough. The run first
reported read the office-1 table for Manhattan lots (and offices 2-5 for sibling lots in other boroughs), so it missed
Manhattan deeds and mortgages filed under offices 2-4 and other-borough sibling deeds filed under office 1. Stage 1b
added every office (acris_master_all). No cohort is redrawn and no definition, window or threshold changes: this stage
lays each affected trigger out both ways, with the verdict each rule gives, so the change can be audited line by line.
"""
import numpy as np
import pandas as pd

from common import Stage
from stage3_features import OFFICE1_COLS
from stage4_stats import PRIMARY, SECONDARY, table_stats, two_by_two, verdict
from stage7_followup import MIN_N, TRIGGERS as FU_TRIGGERS, followup_verdict

PRIMARY_IDS = [t[0] for t in PRIMARY]
# triggers whose inputs include ACRIS deeds or financing (Axis A and its components read violations only)
AFFECTED = ["B1", "B2", "A_AND_B", "B1_deed", "B2_refi", "B2_refi_mtge", "B2_hold", "A_AND_B2"]
HOLDOUT_AFFECTED = ["B2", "B2_refi", "B2_refi_mtge", "B2_hold", "A_AND_B2"]


def _swap(after, before, cols):
    """The 'as first reported' frame: the corrected one with `cols` taken from the office-1 table."""
    g = after.drop(columns=cols).merge(before[["bbl"] + cols], on="bbl", how="left")
    return g[after.columns]


def _row(sample, tid, label, g_before, g_after, col, rule, rule_kind, n_valid_sold=None):
    out = {"sample": sample, "trigger_id": tid, "trigger": label}
    for tag, g in (("before", g_before), ("after", g_after)):
        a, b, c_, d = two_by_two(g, col, rule)
        out.update({"a_%s" % tag: a, "c_%s" % tag: c_, "n_sold": a + b, "n_unsold": c_ + d})
        if rule_kind == "followup" and tid == "H_S_sponsor_sold" and a + c_ < MIN_N:
            out.update({"lift_%s" % tag: None, "lift_ci_lo_%s" % tag: None, "lift_ci_hi_%s" % tag: None,
                        "fisher_p_%s" % tag: None, "verdict_%s" % tag: "COUNTS ONLY (fewer than %d triggered)" % MIN_N})
            continue
        s = table_stats(a, b, c_, d)
        v = (verdict(s) if rule_kind == "primary" else "exploratory (no verdict)" if rule_kind == "secondary"
             else verdict(s) if rule_kind == "same_rule" else followup_verdict(s, n_valid_sold))
        out.update({"lift_%s" % tag: s["lift"], "lift_ci_lo_%s" % tag: s["lift_ci_lo"], "lift_ci_hi_%s" % tag: s["lift_ci_hi"],
                    "fisher_p_%s" % tag: s["fisher_p"], "verdict_%s" % tag: v})
    out["changed"] = (out["a_before"], out["c_before"]) != (out["a_after"], out["c_after"])
    out["verdict_changed"] = out["verdict_before"] != out["verdict_after"]
    return out


def recording_office_fix(con, run_id):
    with Stage(con, run_id, "recording_office_fix") as st:
        trig = {t[0]: t for t in PRIMARY + SECONDARY}
        rows, flips = [], []

        f = con.execute("SELECT * FROM features").df()
        f0 = _swap(f, con.execute("SELECT * FROM features_office1").df(), [c for c in OFFICE1_COLS if c not in ("bbl", "cohort", "b1_linkage_valid")])
        for tid in AFFECTED:
            _, label, pop, col, rule = trig[tid]
            sel = (lambda g: g) if pop == "P_all" else (lambda g: g[g.b1_linkage_valid.astype(bool)])
            kind = "primary" if tid in PRIMARY_IDS else "secondary"
            rows.append(_row("primary", tid, label, sel(f0), sel(f), col, "flag" if kind == "primary" else rule, kind))

        h = con.execute("SELECT * FROM holdout_features").df()
        h0 = _swap(h, con.execute("SELECT * FROM holdout_features_office1").df(),
                   ["hold_years", "last_deed_date", "mtge_age_years", "last_financing_date", "refi_wall", "refi_wall_mtge_only",
                    "long_hold", "signal_B2", "signal_A_and_B2"])
        hh = [g.assign(cohort=np.where(g.cohort == "SOLD_HOLDOUT", "SOLD", "UNSOLD")) for g in (h0, h)]
        for tid in HOLDOUT_AFFECTED:
            _, label, pop, col, rule = trig[tid]
            rows.append(_row("held_out", tid, label, hh[0], hh[1], col, "flag" if tid in PRIMARY_IDS else rule, "same_rule"))

        fe = con.execute("SELECT * FROM followup_features").df()
        fe0 = _swap(fe, con.execute("SELECT * FROM followup_features_office1").df(), ["sibling_sale_win", "sibling_sale_by_sponsor_win"])
        ff = [g.assign(cohort=np.where(g.cohort == "SOLD_HOLDOUT", "SOLD", "UNSOLD")) for g in (fe0, fe)]
        n_valid_sold = int((ff[1].cohort == "SOLD").sum())
        for tid, label, col in FU_TRIGGERS:
            rows.append(_row("follow_up", tid, label, ff[0], ff[1], col, "flag", "followup", n_valid_sold))

        # building-level flag changes behind those rows
        for sample, g0, g1, cols in (("primary", f0, f, ["sibling_deed_win", "signal_B1", "refi_wall", "refi_wall_mtge_only", "long_hold", "signal_B2"]),
                                     ("held_out", h0, h, ["refi_wall", "refi_wall_mtge_only", "long_hold", "signal_B2"]),
                                     ("follow_up", fe0, fe, ["sibling_sale_win", "sibling_sale_by_sponsor_win"])):
            j = g0[["bbl", "cohort"] + cols].merge(g1[["bbl"] + cols], on="bbl", suffixes=("_before", "_after"))
            for col in cols:
                b_, a_ = j[col + "_before"], j[col + "_after"]
                known = b_.notna() & a_.notna()
                b_, a_ = b_.astype("boolean"), a_.astype("boolean")
                sold = j.cohort.isin(["SOLD", "SOLD_HOLDOUT"])
                flips.append({"sample": sample, "flag": col,
                              "on_to_off_sold": int((known & b_ & ~a_ & sold).sum()), "off_to_on_sold": int((known & ~b_ & a_ & sold).sum()),
                              "on_to_off_ctrl": int((known & b_ & ~a_ & ~sold).sum()), "off_to_on_ctrl": int((known & ~b_ & a_ & ~sold).sum())})
        fx = pd.DataFrame(rows)
        fl = pd.DataFrame(flips)
        con.execute("CREATE OR REPLACE TABLE recording_office_fix AS SELECT * FROM fx")
        con.execute("CREATE OR REPLACE TABLE recording_office_flag_changes AS SELECT * FROM fl")
        st.set(records_in=len(f) + len(h) + len(fe), records_out=len(fx), match_rate_pct=None, null_rate_pct=None,
               notes="%d affected triggers laid out as first reported and corrected: %d changed counts, %d changed verdict (%s)." % (
                   len(fx), int(fx.changed.sum()), int(fx.verdict_changed.sum()),
                   ", ".join("%s %s" % (r.sample, r.trigger_id) for r in fx[fx.verdict_changed].itertuples()) or "none"))
