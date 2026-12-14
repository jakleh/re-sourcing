"""Stage 1 - case-control cohort construction (acris_sold_cohort, pluto_control_cohort)."""
from datetime import timedelta

import numpy as np
import pandas as pd

import acquire as A
from common import (AMT_HI, AMT_LO, ARMS_LENGTH_MIN, CORE_PREFIXES, CTRL_DEED_HI, CTRL_DEED_LO, HPD_COVERAGE_MIN,
                    MAX_BLDGAREA, N_CTRL_TARGET, N_SOLD_TARGET, SEED, SOLD_REC_HI, SOLD_REC_LO, Stage, bbl10, jdump,
                    ts_to_date)


def normalize_master(m):
    m = m.copy()
    m["document_amt"] = pd.to_numeric(m["document_amt"], errors="coerce")
    m["percent_trans"] = pd.to_numeric(m["percent_trans"], errors="coerce")
    m["rec_date"] = m["recorded_datetime"].map(ts_to_date)
    m["doc_date"] = m["document_date"].map(ts_to_date)
    # Duplicate document_ids exist in the Socrata table (1,153 extra rows, mostly identical). Keep one row per
    # document: latest document_date, then highest percent_trans (deterministic).
    m = m.sort_values(["document_id", "doc_date", "percent_trans"], ascending=[True, False, False], na_position="last")
    return m.drop_duplicates("document_id", keep="first").reset_index(drop=True)


def load_master(c):
    m, where = A.master_mn(c)
    return normalize_master(m), len(m), where


def load_legals_recent(c):
    l, where = A.legals_mn_recent(c)
    l["bbl"] = [bbl10(a, b, x) for a, b, x in zip(l.borough, l.block, l.lot)]
    return l, where


def load_pluto(c):
    p = A.pluto_mn(c)
    p["bbl"] = p["bbl"].map(lambda x: str(int(float(x))) if isinstance(x, str) and x.strip() else None)
    for col in ["bldgarea", "comarea", "resarea", "retailarea", "officearea", "unitsres", "unitstotal", "numfloors",
                "yearbuilt", "assesstot", "latitude", "longitude", "zipcode", "condono"]:
        p[col] = pd.to_numeric(p[col], errors="coerce")
    p["zipcode"] = p["zipcode"].map(lambda z: None if pd.isna(z) else "%05d" % int(z))
    p["bldgclass"] = p["bldgclass"].where(p["bldgclass"].notna(), None)
    p["ownername"] = p["ownername"].where(p["ownername"].notna(), None)
    return p


def pluto_hygiene_flags(p):
    """Returns a frame of boolean hygiene failures per PLUTO lot (spec section 3, Stage 1)."""
    cls = p["bldgclass"].fillna("")
    own = p["ownername"].fillna("").str.upper()
    f = pd.DataFrame({"bbl": p["bbl"]})
    f["is_condo_class"] = cls.str.startswith("R")
    f["bad_owner"] = (own.str.strip() == "") | (own.str.strip() == "UNAVAILABLE OWNER") | own.str.contains("CONDO", regex=False)
    f["too_big"] = p["bldgarea"].fillna(0) > MAX_BLDGAREA
    f["noncore_class"] = ~cls.str[:1].isin(CORE_PREFIXES)
    return f


def t0_rule(doc_date, rec_date):
    """T0 = document_date when valid (not after recording, at most 365 days before it), else recorded date."""
    if doc_date is not None and rec_date is not None and doc_date <= rec_date and (rec_date - doc_date).days <= 365:
        return doc_date, "document_date"
    return rec_date, "recorded_datetime_fallback"


def acris_sold_cohort(con, c, run_id):
    with Stage(con, run_id, "acris_sold_cohort") as st:
        m, n_master_raw, m_where = load_master(c)
        l, l_where = load_legals_recent(c)
        p = load_pluto(c)
        regs = A.hpd_regs_mn(c)
        regs["bbl"] = [bbl10(1, b, x) for b, x in zip(regs.block, regs.lot)]

        con.execute("CREATE OR REPLACE TABLE acris_master_mn AS SELECT document_id, doc_type, doc_date, rec_date, document_amt, percent_trans FROM m")
        con.execute("CREATE OR REPLACE TABLE acris_legals_mn_recent AS SELECT * FROM l")
        con.execute("CREATE OR REPLACE TABLE pluto_mn AS SELECT * FROM p")
        con.execute("CREATE OR REPLACE TABLE hpd_registrations_mn AS SELECT * FROM regs")

        funnel = []

        def log(step, n_docs, n_rows, n_bbls, dropped, why):
            funnel.append({"step": len(funnel) + 1, "rule": step, "docs_remaining": n_docs, "legal_rows_remaining": n_rows,
                           "bbls_remaining": n_bbls, "dropped": dropped, "why": why})

        d = m[(m.doc_type == "DEED") & (m.document_amt >= AMT_LO) & (m.document_amt <= AMT_HI)
              & (m.rec_date >= SOLD_REC_LO) & (m.rec_date <= SOLD_REC_HI)].copy()
        log("ACRIS Master: doc_type='DEED', $3M-$30M, recorded 2025-01-01..2026-10-31, Manhattan", len(d), None, None, None,
            "server-side filtered pull (%d raw rows incl. %d duplicate document_id rows)" % (n_master_raw, n_master_raw - len(m)))
        pt = d["percent_trans"]
        bad_pt = pt.notna() & (pt != 0) & (pt != 100)
        log("percent_trans = 100 where populated", int((~bad_pt).sum()), None, None, int(bad_pt.sum()), "partial-interest transfers dropped")
        d = d[~bad_pt]
        j = d.merge(l, on="document_id", how="inner")
        n_condo_docs = d["document_id"].nunique() - j["document_id"].nunique()
        log("Join ACRIS Legals (borough 1, lot < 1001)", j["document_id"].nunique(), len(j), j["bbl"].nunique(), n_condo_docs,
            "documents whose only Manhattan legals are condo-unit lots (lot >= 1001)")
        rights = (j.air_rights == "Y") | (j.subterranean_rights == "Y") | (j.partial_lot == "P")
        j = j[~rights]
        log("Whole-lot conveyances only", j["document_id"].nunique(), len(j), j["bbl"].nunique(), int(rights.sum()),
            "air-rights, subterranean-rights or partial-lot legal rows dropped")
        n_lots = j.groupby("document_id")["bbl"].nunique().rename("n_bbls_on_deed")
        j = j.merge(n_lots, on="document_id")
        jp = j.merge(p, on="bbl", how="left", suffixes=("_legal", ""))
        nomatch = jp["bldgclass"].isna() & jp["ownername"].isna() & jp["bldgarea"].isna()
        log("Join PLUTO 26v3 on 10-digit BBL", jp.loc[~nomatch, "document_id"].nunique(), int((~nomatch).sum()),
            jp.loc[~nomatch, "bbl"].nunique(), int(nomatch.sum()), "legal rows with no PLUTO lot")
        jp = jp[~nomatch].copy()
        fl = pluto_hygiene_flags(jp)
        for col, why in [("is_condo_class", "condo building class R*"),
                         ("bad_owner", "ownername null / UNAVAILABLE OWNER / contains CONDO"),
                         ("too_big", "bldgarea > 250,000 sq ft (institutional mega-tower)"),
                         ("noncore_class", "building class outside C*/D*/K*/O*/S*")]:
            keep = ~fl[col].values
            log("Exclude: " + why, jp.loc[keep, "document_id"].nunique(), int(keep.sum()), jp.loc[keep, "bbl"].nunique(),
                int((~keep).sum()), why)
            jp, fl = jp[keep], fl[keep]
        t0 = [t0_rule(a, b) for a, b in zip(jp.doc_date, jp.rec_date)]
        jp["t0"] = [x[0] for x in t0]
        jp["t0_source"] = [x[1] for x in t0]
        jp = jp.sort_values(["bbl", "t0", "document_id"]).drop_duplicates("bbl", keep="first")
        log("Deduplicate to 1 row per BBL (earliest qualifying deed)", jp["document_id"].nunique(), len(jp), len(jp), None,
            "repeat sales of the same BBL in the window collapse to the first")
        eligible = jp.copy()
        eligible["prefix"] = eligible["bldgclass"].str[:1]

        # Section-5 scope check: HPD registration coverage by class prefix (registration = gateway to contacts)
        reg_bbls = set(regs["bbl"].dropna())
        eligible["hpd_registered"] = eligible["bbl"].isin(reg_bbls)
        cov = eligible.groupby("prefix")["hpd_registered"].agg(["sum", "count"])
        cov["pct"] = cov["sum"] / cov["count"]
        ko = eligible[eligible.prefix.isin(["K", "O"])]
        ko_cov = float(ko["hpd_registered"].mean()) if len(ko) else 1.0
        if ko_cov < HPD_COVERAGE_MIN:
            scope = ("C", "D", "S")
            scope_note = ("Section-5 fallback applied: HPD registration coverage for K*/O* SOLD lots is %.1f%% (< %.0f%%), "
                          "so the primary cohort is restricted to C*/D*/S* (multifamily and mixed-use)." % (100 * ko_cov, 100 * HPD_COVERAGE_MIN))
        else:
            scope = CORE_PREFIXES
            scope_note = "K*/O* HPD coverage %.1f%% >= %.0f%%; all core classes kept." % (100 * ko_cov, 100 * HPD_COVERAGE_MIN)
        pool = eligible[eligible.prefix.isin(scope)].sort_values("bbl").reset_index(drop=True)
        log("Scope: " + "/".join(p_ + "*" for p_ in scope), pool["document_id"].nunique(), len(pool), len(pool),
            len(eligible) - len(pool), scope_note)
        rng = np.random.default_rng(SEED)
        if len(pool) > N_SOLD_TARGET:
            idx = np.sort(rng.choice(len(pool), size=N_SOLD_TARGET, replace=False))
            sold = pool.iloc[idx].copy()
        else:
            sold = pool.copy()
        log("Deterministic random sample (seed 42) to target N", sold["document_id"].nunique(), len(sold), len(sold),
            len(pool) - len(sold), "spec target N = 100-150 SOLD BBLs")

        sold["cohort"] = "SOLD"
        sold["deed_amt"] = sold["document_amt"]
        keep_cols = ["bbl", "cohort", "t0", "t0_source", "document_id", "doc_date", "rec_date", "deed_amt", "percent_trans",
                     "n_bbls_on_deed", "address", "zipcode", "bldgclass", "prefix", "ownername", "ownertype", "bldgarea",
                     "unitsres", "unitstotal", "numfloors", "yearbuilt", "assesstot", "latitude", "longitude", "hpd_registered",
                     "street_number", "street_name"]
        sold = sold[keep_cols]
        eligible_out = eligible[["bbl", "t0", "document_id", "document_amt", "bldgclass", "prefix", "hpd_registered"]]
        con.execute("CREATE OR REPLACE TABLE sold_eligible_pool AS SELECT * FROM eligible_out")
        con.execute("CREATE OR REPLACE TABLE cohort_sold AS SELECT * FROM sold")
        fdf = pd.DataFrame(funnel)
        con.execute("CREATE OR REPLACE TABLE sold_hygiene_funnel AS SELECT * FROM fdf")
        covdf = cov.reset_index().rename(columns={"sum": "hpd_registered", "count": "eligible_lots"})
        con.execute("CREATE OR REPLACE TABLE hpd_coverage_by_prefix_sold_pool AS SELECT * FROM covdf")
        con.execute("CREATE OR REPLACE TABLE design_params AS SELECT * FROM (VALUES ('scope', ?), ('scope_note', ?), "
                    "('master_where', ?), ('legals_recent_where', ?)) t(k, v)", ["/".join(scope), scope_note, m_where, l_where])
        n_fallback = int((sold.t0_source != "document_date").sum())
        st.set(records_in=len(d), records_out=len(sold),
               match_rate_pct=100.0 * len(pool) / max(1, len(d)),
               null_rate_pct=100.0 * n_fallback / max(1, len(sold)),
               notes="%d DEED docs $3M-$30M -> %d eligible C/D/K/O/S BBLs -> scope %s pool %d -> sampled %d. %s "
                     "T0 fell back to recorded_datetime for %d SOLD rows (null_rate = T0 fallback share). match_rate = pool/deeds."
                     % (len(d), len(eligible), "/".join(scope), len(pool), len(sold), scope_note, n_fallback))
    return sold, scope


def pluto_control_cohort(con, c, run_id, sold, scope):
    with Stage(con, run_id, "pluto_control_cohort") as st:
        p = con.execute("SELECT * FROM pluto_mn").df()
        m = con.execute("SELECT * FROM acris_master_mn").df()
        l = con.execute("SELECT * FROM acris_legals_mn_recent").df()
        pool_bbls = set(con.execute("SELECT bbl FROM sold_eligible_pool").df()["bbl"])
        regs = con.execute("SELECT bbl FROM hpd_registrations_mn").df()
        fl = pluto_hygiene_flags(p)
        u = p[~(fl.is_condo_class | fl.bad_owner | fl.too_big | fl.noncore_class).values].copy()
        n_hyg = len(u)
        u["prefix"] = u["bldgclass"].str[:1]
        u = u[u.prefix.isin(scope)]
        n_scope = len(u)
        lo_area, hi_area = np.percentile(sold["bldgarea"].astype(float), [5, 95])
        u = u[(u.bldgarea >= lo_area) & (u.bldgarea <= hi_area)]
        n_size = len(u)
        u = u[~u.bbl.isin(pool_bbls)]
        n_notpool = len(u)
        rec = pd.to_datetime(m["rec_date"])
        deeds = m[(m.doc_type == "DEED") & (m.document_amt >= ARMS_LENGTH_MIN) & (rec >= pd.Timestamp(CTRL_DEED_LO))
                  & (rec <= pd.Timestamp(CTRL_DEED_HI))]
        sold_bbls_recent = set(deeds.merge(l, on="document_id")["bbl"].dropna())
        u = u[~u.bbl.isin(sold_bbls_recent)].sort_values("bbl").reset_index(drop=True)
        n_unsold = len(u)

        ctrl, terc = match_controls(sold, u, N_CTRL_TARGET)
        t0s = np.array(sorted(sold["t0"]))
        ctrl["t0_source"] = "pseudo_T0_sampled_from_SOLD_T0s_seed42"
        ctrl["cohort"] = "UNSOLD"
        ctrl["hpd_registered"] = ctrl["bbl"].isin(set(regs["bbl"].dropna()))
        for col in ["document_id", "doc_date", "rec_date", "deed_amt", "percent_trans", "n_bbls_on_deed", "street_number", "street_name"]:
            ctrl[col] = None
        cols = ["bbl", "cohort", "t0", "t0_source", "document_id", "doc_date", "rec_date", "deed_amt", "percent_trans",
                "n_bbls_on_deed", "address", "zipcode", "bldgclass", "prefix", "ownername", "ownertype", "bldgarea",
                "unitsres", "unitstotal", "numfloors", "yearbuilt", "assesstot", "latitude", "longitude", "hpd_registered",
                "street_number", "street_name", "match_level", "matched_to_sold_bbl"]
        ctrl = ctrl[cols]
        con.execute("CREATE OR REPLACE TABLE cohort_unsold_candidates AS SELECT * FROM ctrl")

        # ---- verification via full per-BBL ACRIS history (also feeds Axis B2) ----
        all_bbls = sorted(set(sold["bbl"]) | set(ctrl["bbl"]))
        lg = A.legals_by_bbls(c, all_bbls, "acris_legals_cohort_full")
        lg["bbl"] = [bbl10(a, b, x) for a, b, x in zip(lg.borough, lg.block, lg.lot)]
        con.execute("CREATE OR REPLACE TABLE cohort_legals_full AS SELECT * FROM lg")
        hist = lg.merge(m, on="document_id", how="inner")
        hrec = pd.to_datetime(hist["rec_date"])
        bad = hist[(hist.doc_type == "DEED") & (hist.document_amt >= ARMS_LENGTH_MIN) & (hrec >= pd.Timestamp(CTRL_DEED_LO))
                   & (hrec <= pd.Timestamp(CTRL_DEED_HI)) & hist.bbl.isin(set(ctrl["bbl"]))]
        failed = sorted(set(bad["bbl"]))
        ctrl = ctrl[~ctrl.bbl.isin(failed)].copy()
        con.execute("CREATE OR REPLACE TABLE control_verification_failures AS SELECT * FROM bad")
        sold_ok = hist[(hist.doc_type == "DEED") & hist.bbl.isin(set(sold["bbl"]))]
        sold_verified = set(sold_ok.merge(sold[["bbl", "document_id"]], on=["bbl", "document_id"])["bbl"])
        sold2 = sold.copy()
        sold2["deed_verified_in_bbl_history"] = sold2["bbl"].isin(sold_verified)
        ctrl["deed_verified_in_bbl_history"] = None
        cohort_df = pd.concat([sold2.assign(match_level=None, matched_to_sold_bbl=None), ctrl], ignore_index=True)
        con.execute("CREATE OR REPLACE TABLE cohort AS SELECT * FROM cohort_df")
        con.execute("CREATE OR REPLACE TABLE design_params_ctrl AS SELECT * FROM (VALUES ('ctrl_bldgarea_p5', ?), ('ctrl_bldgarea_p95', ?), "
                    "('size_tercile_cut1', ?), ('size_tercile_cut2', ?)) t(k, v)",
                    [str(lo_area), str(hi_area), str(terc[0]), str(terc[1])])
        lvl_counts = ctrl["match_level"].value_counts().to_dict()
        st.set(records_in=n_hyg, records_out=len(ctrl), match_rate_pct=100.0 * len(ctrl) / N_CTRL_TARGET,
               null_rate_pct=100.0 * (1 - float(ctrl["hpd_registered"].mean())),
               notes=("PLUTO MN hygiene universe %d -> scope %d -> SOLD size band [P5 %.0f, P95 %.0f] sq ft %d -> minus SOLD-eligible pool %d "
                      "-> minus any DEED >= $1M recorded 2024-07-01..2026-12-01 (ACRIS legals since 2023 x master) %d unsold lots. "
                      "Matched %d controls; match levels %s. Pseudo-T0 drawn with seed 42 from the %d SOLD T0s. "
                      "Full per-BBL ACRIS history pulled for %d cohort BBLs (%d legal rows): %d controls failed the no-deed check "
                      "and were dropped (%s); %d/%d SOLD deeds re-found in the per-BBL history."
                      % (n_hyg, n_scope, lo_area, hi_area, n_size, n_notpool, n_unsold, len(ctrl) + len(failed), jdump(lvl_counts),
                         len(t0s), len(all_bbls), len(lg), len(failed), ",".join(failed) or "none", len(sold_verified), len(sold))))
    return ctrl


def match_controls(sold, u, n_target, seed=SEED):
    """Frequency matching with a fallback ladder of strata. Each SOLD building requests one control (extra
    requests drawn with the seed), taken from its finest non-exhausted stratum: (class, zip) ->
    (class, size tercile) -> (prefix, zip) -> (prefix, size tercile) -> (prefix). Pseudo-T0s are drawn with
    the same seed from the SOLD T0s."""
    u = u.copy()
    sold = sold.copy()
    terc = np.percentile(sold["bldgarea"].astype(float), [33.333, 66.667])

    def band(a):
        return "S" if a <= terc[0] else ("M" if a <= terc[1] else "L")
    u["size_band"] = u["bldgarea"].map(band)
    sold["size_band"] = sold["bldgarea"].astype(float).map(band)
    if "prefix" not in sold:
        sold["prefix"] = sold["bldgclass"].str[:1]
    ladders = [("bldgclass", "zipcode"), ("bldgclass", "size_band"), ("prefix", "zipcode"), ("prefix", "size_band"), ("prefix",)]
    rng = np.random.default_rng(seed)
    order = list(sold.sort_values("bbl").index)
    extra = n_target - len(order)
    requests = order + (list(rng.choice(order, size=extra, replace=False)) if 0 < extra <= len(order) else
                        list(rng.choice(order, size=max(0, extra), replace=True)))
    taken, picks = set(), []
    avail = {}
    for lvl in ladders:
        avail[lvl] = {k: list(g.index) for k, g in u.groupby(list(lvl))}
    for si in requests:
        srow = sold.loc[si]
        for lvl in ladders:
            key = tuple(srow[x] for x in lvl) if len(lvl) > 1 else srow[lvl[0]]
            cand = [ix for ix in avail[lvl].get(key, []) if ix not in taken]
            if cand:
                got = cand[int(rng.integers(len(cand)))]
                picks.append((got, "+".join(lvl), srow["bbl"]))
                taken.add(got)
                break
    ctrl = u.loc[[g for g, _, _ in picks]].copy()
    ctrl["match_level"] = [lv for _, lv, _ in picks]
    ctrl["matched_to_sold_bbl"] = [sb for _, _, sb in picks]
    rng_t0 = np.random.default_rng(seed)
    ctrl["t0"] = list(rng_t0.choice(np.array(sorted(sold["t0"])), size=len(ctrl), replace=True))
    return ctrl, terc


def recording_offices(con, c, run_id):
    """Stage 1b, added 2026-12-14 after the first results were reported (see the brief's correction note).

    ACRIS Master's recorded_borough is the office a document was recorded in, not the property's borough. The Stage 1
    pull (recorded_borough = 1) holds most documents citywide, but some Manhattan deeds and mortgages carry office 2, 3
    or 4. This stage pulls every other office with the same filters (one request) and builds acris_master_all, which
    every later step that reads a building's ACRIS history uses.

    The cohorts are not redrawn: the SOLD frame and the control candidate filter keep the office-1 table, so the seeded
    draws stay as they were. The checks that protect the design are repeated with every office: a control with a deed of
    $1M+ recorded 2024-07-01..2026-12-01 is dropped (the Stage 1 rule), and an eligible sale whose T0 would move to an
    earlier qualifying deed stops the run. Qualifying sales the frame missed are listed in sale_frame_office_gap."""
    with Stage(con, run_id, "recording_offices") as st:
        raw, where = A.master_other_offices(c)
        o = normalize_master(raw)
        o["recorded_office"] = o["recorded_borough"].astype(str)
        cols = "document_id, doc_type, doc_date, rec_date, document_amt, percent_trans"
        con.execute("CREATE OR REPLACE TABLE acris_master_other_offices AS SELECT %s, recorded_office FROM o" % cols)
        overlap = con.execute("SELECT count(*) FROM acris_master_other_offices JOIN acris_master_mn USING (document_id)").fetchone()[0]
        if overlap:
            raise RuntimeError("%d documents appear under office 1 and under another office" % overlap)
        con.execute("CREATE OR REPLACE TABLE acris_master_all AS SELECT %s, '1' AS recorded_office FROM acris_master_mn "
                    "UNION ALL SELECT %s, recorded_office FROM acris_master_other_offices" % (cols, cols))
        con.execute("INSERT INTO design_params VALUES ('master_other_offices_where', ?)", [where])
        m = con.execute("SELECT * FROM acris_master_all").df()
        m["rec_date"] = pd.to_datetime(m["rec_date"]).dt.date
        m["doc_date"] = pd.to_datetime(m["doc_date"]).dt.date

        # 1. controls: the Stage 1 no-deed check, repeated with every office
        coh = con.execute("SELECT bbl, cohort FROM cohort").df()
        lg = con.execute("SELECT DISTINCT document_id, bbl FROM cohort_legals_full").df()
        hist = lg.merge(m, on="document_id")
        bad = hist[(hist.doc_type == "DEED") & (hist.document_amt >= ARMS_LENGTH_MIN) & (hist.rec_date >= CTRL_DEED_LO)
                   & (hist.rec_date <= CTRL_DEED_HI) & hist.bbl.isin(set(coh.loc[coh.cohort == "UNSOLD", "bbl"]))]
        failed = sorted(set(bad.bbl))
        con.execute("CREATE OR REPLACE TABLE control_verification_failures_offices AS SELECT * FROM bad")
        if failed:
            con.execute("DELETE FROM cohort WHERE bbl IN (%s)" % ",".join("'%s'" % b for b in failed))

        # 2. eligible sales: an earlier qualifying deed under another office would move T0
        q = m[(m.recorded_office != "1") & (m.doc_type == "DEED") & (m.document_amt >= AMT_LO) & (m.document_amt <= AMT_HI)
              & (m.rec_date >= SOLD_REC_LO) & (m.rec_date <= SOLD_REC_HI)]
        q = q[~(q.percent_trans.notna() & (q.percent_trans != 0) & (q.percent_trans != 100))]
        l = con.execute("SELECT * FROM acris_legals_mn_recent").df()
        j = q.merge(l, on="document_id")
        j = j[~((j.air_rights == "Y") | (j.subterranean_rights == "Y") | (j.partial_lot == "P"))].copy()
        j["t0"] = [t0_rule(a, b)[0] for a, b in zip(j.doc_date, j.rec_date)]
        pool = con.execute("SELECT bbl, t0 FROM sold_eligible_pool").df()
        pool["t0"] = pd.to_datetime(pool["t0"]).dt.date
        moved = j.merge(pool, on="bbl", suffixes=("", "_pool"))
        moved = moved[moved.t0 < moved.t0_pool]
        if len(moved):
            raise RuntimeError("other-office deeds would move T0 for %s" % sorted(set(moved.bbl)))

        # 3. the frame gap: qualifying sales of lots outside the pool, through the Stage 1 PLUTO hygiene and scope rules
        p = con.execute("SELECT * FROM pluto_mn").df()
        g = j[~j.bbl.isin(set(pool.bbl))].merge(p, on="bbl", suffixes=("_legal", ""))
        fl = pluto_hygiene_flags(g)
        g = g[~(fl.is_condo_class | fl.bad_owner | fl.too_big | fl.noncore_class).values]
        scope = dict(con.execute("SELECT k, v FROM design_params").fetchall())["scope"].split("/")
        g = g[g.bldgclass.str[:1].isin(scope)].sort_values(["bbl", "t0", "document_id"]).drop_duplicates("bbl", keep="first")
        gap = g[["bbl", "address", "zipcode", "bldgclass", "bldgarea", "ownername", "document_id", "recorded_office", "doc_date",
                 "rec_date", "t0", "document_amt"]].sort_values(["t0", "bbl"]).reset_index(drop=True)
        con.execute("CREATE OR REPLACE TABLE sale_frame_office_gap AS SELECT * FROM gap")

        # 4. how common it is: Manhattan whole-lot deeds of $1M+ with document IDs from 2023-2026 (the legals pull's span)
        dm = m[(m.doc_type == "DEED") & (m.document_amt >= ARMS_LENGTH_MIN)].merge(l[["document_id"]].drop_duplicates(), on="document_id")
        n_scope = con.execute("SELECT count(*) FROM sold_eligible_pool WHERE prefix IN (%s)" % ",".join("'%s'" % x for x in scope)).fetchone()[0]
        audit = [("other_office_rows_raw", len(raw)), ("other_office_documents", len(o)),
                 ("mn_deeds_1m_docid_2023_2026", dm.document_id.nunique()),
                 ("mn_deeds_1m_docid_2023_2026_other_office", dm[dm.recorded_office != "1"].document_id.nunique()),
                 ("primary_controls_failing", len(failed)), ("eligible_sales_t0_moved", 0),
                 ("frame_gap_lots", len(gap)), ("scope_pool_lots", n_scope)]
        ad = pd.DataFrame(audit, columns=["k", "n"])
        con.execute("CREATE OR REPLACE TABLE recording_office_audit AS SELECT * FROM ad")
        st.set(records_in=len(raw), records_out=len(o), match_rate_pct=None, null_rate_pct=None,
               notes=("%d documents (DEED >= $1M since 2009, MTGE/M&CON/AGMT >= $1M since 2014) filed under offices other than 1 "
                      "(%d raw rows); acris_master_all = %d office-1 + %d other. Manhattan deeds >= $1M with 2023-2026 document IDs: "
                      "%d of %d under another office. Primary controls failing the no-deed check with every office: %d. "
                      "Eligible sales whose T0 would move: 0. Scope-eligible sales outside the frame (deed under another office): %d."
                      % (len(o), len(raw), con.execute("SELECT count(*) FROM acris_master_mn").fetchone()[0], len(o),
                         dm[dm.recorded_office != "1"].document_id.nunique(), dm.document_id.nunique(), len(failed), len(gap))))
