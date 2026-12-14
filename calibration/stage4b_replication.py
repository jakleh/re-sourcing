"""Stage 4b - held-out replication (added after the primary verdicts; definitions unchanged).

The primary cohort sampled 150 of the 587 scope-eligible SOLD buildings. The other 437 were never looked
at. This stage builds a fresh matched control set for them with the identical procedure (seed 42) and
re-tests every trigger that does not need HPD sponsor links (Axis A, Axis B2 and their components) with
the PRE-REGISTERED definitions. It never changes a primary verdict; it reports whether each in-sample
result holds up on data the analysis has not seen. Axis B1 is not replicated (it needs a seller-era HPD
registration, which the current-only HPD data cannot supply for most sold buildings).
"""
from datetime import timedelta

import numpy as np
import pandas as pd

import acquire as A
from common import ARMS_LENGTH_MIN, CTRL_DEED_HI, CTRL_DEED_LO, N_CTRL_TARGET, N_SOLD_TARGET, WIN_FAR, WIN_NEAR, Stage, bbl10
from stage1_cohorts import match_controls, pluto_hygiene_flags
from stage3_features import axis_a_counts, capital_features, flags_from_counts
from stage4_stats import PRIMARY, SECONDARY, table_stats, two_by_two, verdict

REPLICATE = [t for t in PRIMARY + SECONDARY if t[2] == "P_all"]


def holdout_replication(con, c, run_id):
    with Stage(con, run_id, "holdout_replication") as st:
        pool = con.execute("SELECT * FROM sold_eligible_pool").df()
        scope = dict(con.execute("SELECT k, v FROM design_params").fetchall())["scope"].split("/")
        prim = con.execute("SELECT bbl, cohort FROM cohort").df()
        p = con.execute("SELECT * FROM pluto_mn").df()
        ho = pool[pool.prefix.isin(scope) & ~pool.bbl.isin(set(prim.bbl))].copy()
        ho = ho.merge(p[["bbl", "address", "zipcode", "bldgarea", "ownername", "ownertype", "unitsres", "yearbuilt"]], on="bbl")
        ho["t0"] = pd.to_datetime(ho["t0"]).dt.date
        ho = ho.sort_values("bbl").reset_index(drop=True)
        n_ctrl = int(round(len(ho) * N_CTRL_TARGET / N_SOLD_TARGET))

        fl = pluto_hygiene_flags(p)
        u = p[~(fl.is_condo_class | fl.bad_owner | fl.too_big | fl.noncore_class).values].copy()
        u["prefix"] = u["bldgclass"].str[:1]
        u = u[u.prefix.isin(scope)]
        cuts = dict(con.execute("SELECT k, v FROM design_params_ctrl").fetchall())
        u = u[(u.bldgarea >= float(cuts["ctrl_bldgarea_p5"])) & (u.bldgarea <= float(cuts["ctrl_bldgarea_p95"]))]
        u = u[~u.bbl.isin(set(pool.bbl)) & ~u.bbl.isin(set(prim.bbl))]
        m = con.execute("SELECT * FROM acris_master_mn").df()
        m["rec_date"] = pd.to_datetime(m["rec_date"]).dt.date
        l = con.execute("SELECT document_id, bbl FROM acris_legals_mn_recent").df()
        dd = m[(m.doc_type == "DEED") & (m.document_amt >= ARMS_LENGTH_MIN) & (m.rec_date >= CTRL_DEED_LO) & (m.rec_date <= CTRL_DEED_HI)]
        u = u[~u.bbl.isin(set(dd.merge(l, on="document_id")["bbl"]))].sort_values("bbl").reset_index(drop=True)
        ctrl, _ = match_controls(ho, u, n_ctrl)
        ctrl["t0"] = pd.to_datetime(ctrl["t0"]).dt.date

        bbls = sorted(set(ho.bbl) | set(ctrl.bbl))
        lg = A.legals_by_bbls(c, bbls, "acris_legals_holdout_full")
        lg["bbl"] = [bbl10(a, b, x) for a, b, x in zip(lg.borough, lg.block, lg.lot)]
        hist = lg[["document_id", "bbl"]].drop_duplicates().merge(m, on="document_id")
        bad = hist[(hist.doc_type == "DEED") & (hist.document_amt >= ARMS_LENGTH_MIN) & (hist.rec_date >= CTRL_DEED_LO)
                   & (hist.rec_date <= CTRL_DEED_HI) & hist.bbl.isin(set(ctrl.bbl))]
        failed = sorted(set(bad.bbl))
        ctrl = ctrl[~ctrl.bbl.isin(failed)]
        coh = pd.concat([ho.assign(cohort="SOLD_HOLDOUT")[["bbl", "cohort", "t0", "bldgclass", "zipcode", "bldgarea", "address", "document_id"]],
                         ctrl.assign(cohort="UNSOLD_HOLDOUT", document_id=None)[["bbl", "cohort", "t0", "bldgclass", "zipcode", "bldgarea", "address", "document_id", "match_level"]]],
                        ignore_index=True)
        coh["win_lo"] = [t - timedelta(days=WIN_FAR) for t in coh.t0]
        coh["win_hi"] = [t - timedelta(days=WIN_NEAR) for t in coh.t0]
        con.execute("CREATE OR REPLACE TABLE holdout_cohort AS SELECT * FROM coh")
        con.execute("CREATE OR REPLACE TABLE holdout_legals_full AS SELECT * FROM lg")

        ecb = con.execute("SELECT * FROM viol_ecb_mn").df()
        dob = con.execute("SELECT * FROM viol_dob_haz_mn").df()
        hpd = con.execute("SELECT * FROM viol_hpd_c_mn").df()
        for df in (ecb, dob, hpd):
            df["signal_date"] = pd.to_datetime(df["signal_date"]).dt.date
        keyrows = coh[["bbl", "win_lo", "win_hi"]].rename(columns={"bbl": "key"})
        keyrows["match"] = keyrows["key"]
        cnt, evid = axis_a_counts(ecb.rename(columns={"bbl": "m_ecb"}).dropna(subset=["m_ecb", "signal_date"]),
                                  dob.rename(columns={"bbl": "m_dob"}).dropna(subset=["m_dob", "signal_date"]),
                                  hpd.rename(columns={"bbl": "m_hpd"}).dropna(subset=["m_hpd", "signal_date"]), keyrows)
        fa = pd.DataFrame([dict(flags_from_counts(cnt.get(b, {})), bbl=b) for b in coh.bbl])
        b2, ev2 = capital_features(hist, {r.bbl: r.t0 - timedelta(days=WIN_NEAR) for r in coh.itertuples()})
        f = coh.merge(fa, on="bbl").merge(b2, on="bbl")
        f["signal_A_and_B2"] = f["signal_A"] & f["signal_B2"]
        f["cohort_primary_label"] = np.where(f.cohort == "SOLD_HOLDOUT", "SOLD", "UNSOLD")
        con.execute("CREATE OR REPLACE TABLE holdout_features AS SELECT * FROM f")

        ev = pd.DataFrame([dict(x, axis="A") for x in evid] + [dict(x, axis="B2") for x in ev2]).rename(columns={"key": "bbl"})
        ev = ev.merge(coh[["bbl", "cohort", "t0", "win_lo", "win_hi"]], on="bbl")
        ev["source_id"] = ev["source_id"].astype(str)
        ev["via_sibling_bbl"] = None
        con.execute("DELETE FROM feature_events WHERE cohort IN ('SOLD_HOLDOUT', 'UNSOLD_HOLDOUT')")
        con.execute("INSERT INTO feature_events SELECT bbl, cohort, t0, win_lo, win_hi, axis, component, signal_date, n, "
                    "source_dataset, source_id, CAST(via_sibling_bbl AS VARCHAR) FROM ev")

        g = f.rename(columns={"cohort": "cohort_raw", "cohort_primary_label": "cohort"})
        prim_stats = con.execute("SELECT * FROM calibration_stats").df().set_index("trigger_id")
        rows = []
        for tid, label, pop, col, rule in REPLICATE:
            tier = "primary" if (tid, label, pop, col, rule) in PRIMARY else "secondary"
            a, b, c_, d = two_by_two(g, col, "flag" if tier == "primary" else rule)
            s = table_stats(a, b, c_, d)
            s.update({"trigger_id": tid, "trigger": label, "tier": tier, "feature_col": col, "rule": rule,
                      "same_rule_verdict": verdict(s),
                      "in_sample_lift": float(prim_stats.loc[tid, "lift"]), "in_sample_p": float(prim_stats.loc[tid, "fisher_p"]),
                      "in_sample_verdict": prim_stats.loc[tid, "verdict"]})
            s["direction_replicates"] = bool((s["lift"] > 1) == (s["in_sample_lift"] > 1))
            rows.append(s)
        rs = pd.DataFrame(rows)
        con.execute("CREATE OR REPLACE TABLE replication_stats AS SELECT * FROM rs")
        st.set(records_in=len(ho) + n_ctrl, records_out=len(f), match_rate_pct=100.0 * len(ctrl) / n_ctrl, null_rate_pct=None,
               notes=("Held-out SOLD %d (scope pool minus the 150 sampled); matched controls %d of %d requested (%d dropped by the "
                      "full-history no-deed check). %d legal rows pulled. Same definitions, same windows. "
                      % (len(ho), len(ctrl), n_ctrl, len(failed), len(lg)) +
                      "; ".join("%s lift %.2f p %.4f" % (r.trigger_id, r.lift, r.fisher_p) for r in rs.itertuples())))
