"""Stage 3 - point-in-time features: every signal must sit inside [T0-545d, T0-180d].

feature_events holds one row per counted record (own building or sibling), with its signal_date, so the
anti-leakage assertion in verify_calibration.py can be run over the raw evidence, not just the flags.
"""
from datetime import date, timedelta

import numpy as np
import pandas as pd

import acquire as A
from common import (ARMS_LENGTH_MIN, FIN_TYPES, HOLD_LONG_YEARS, LIVE_LOOKBACK, LIVE_OBS, REFI_HI, REFI_LO, WIN_FAR,
                    WIN_NEAR, Stage, bbl10, ts_to_date, ymd_to_date)


def _d(x):
    return pd.to_datetime(x).date() if x is not None and not (isinstance(x, float) and np.isnan(x)) else None


def cohort_frame(con):
    coh = con.execute("SELECT * FROM cohort").df()
    coh["t0"] = pd.to_datetime(coh["t0"]).dt.date
    coh["win_lo"] = [t - timedelta(days=WIN_FAR) for t in coh.t0]
    coh["win_hi"] = [t - timedelta(days=WIN_NEAR) for t in coh.t0]
    return coh


def union_bounds(coh):
    lo = min(coh.win_lo)
    hi_hist = max(coh.win_hi)
    hi = max(hi_hist, LIVE_OBS)
    lo = min(lo, LIVE_OBS - timedelta(days=LIVE_LOOKBACK))
    return lo, hi_hist, hi


def normalize_ecb(e):
    e = e.drop_duplicates("ecb_violation_number").copy()
    e["bbl"] = [bbl10(a, b, x) for a, b, x in zip(e.boro, e.block, e.lot)]
    e["signal_date"] = e["issue_date"].map(ymd_to_date)
    txt = (e["violation_description"].fillna("") + " " + e["section_law_description1"].fillna("")).str.upper()
    e["is_class1_swo"] = (e["severity"].fillna("") == "CLASS - 1") | txt.str.contains("STOP WORK", regex=False)
    e["is_swo_text"] = txt.str.contains("STOP WORK", regex=False)
    return e


def normalize_dob(d):
    d = d.drop_duplicates("isn_dob_bis_viol").copy()
    d["bbl"] = [bbl10(a, b, x) for a, b, x in zip(d.boro, d.block, d.lot)]
    d["signal_date"] = d["issue_date"].map(ymd_to_date)
    return d


def normalize_hpd(h, boro_col=None):
    h = h.copy()
    boro = h[boro_col] if boro_col else 1
    h["bbl"] = [bbl10(b, bl, lt) for b, bl, lt in zip((boro if boro_col else [1] * len(h)), h.block, h.lot)]
    h["signal_date"] = h["novissueddate"].map(ts_to_date)
    h["n"] = pd.to_numeric(h["n"]).astype(int)
    return h


def axis_a_counts(events_ecb, events_dob, events_hpd, keyrows):
    """keyrows: DataFrame with columns key (subject id), match (bbl/bin/buildingid), win_lo, win_hi.
    Returns per-key counts and the list of evidence rows (signal_date inside the window)."""
    out, evid = {}, []

    def add(df, match_col, comp_fn, source):
        if df.empty:
            return
        j = keyrows.merge(df, left_on="match", right_on=match_col, how="inner")
        j = j[(j.signal_date >= j.win_lo) & (j.signal_date <= j.win_hi)]
        for _, r in j.iterrows():
            for comp, n in comp_fn(r):
                out.setdefault(r["key"], {}).setdefault(comp, 0)
                out[r["key"]][comp] += n
                evid.append({"key": r["key"], "component": comp, "signal_date": r["signal_date"], "n": n,
                             "source_dataset": source, "source_id": r.get("_sid")})

    add(events_ecb, "m_ecb", lambda r: [("dob_ecb_count_win", 1)] + ([("ecb_class1_swo_win", 1)] if r["is_class1_swo"] else []), "6bgk-3dad")
    add(events_dob, "m_dob", lambda r: [("dob_haz_viol_win", 1)], "3h2n-5cm9")
    add(events_hpd, "m_hpd", lambda r: [("hpd_class_c_win", int(r["n"]))], "wvxf-dwi5")
    return out, evid


def flags_from_counts(cnt):
    e = cnt.get("dob_ecb_count_win", 0)
    c1 = cnt.get("ecb_class1_swo_win", 0)
    dz = cnt.get("dob_haz_viol_win", 0)
    hc = cnt.get("hpd_class_c_win", 0)
    haz = c1 + dz
    sev = e + dz + hc
    return {"dob_ecb_count_win": e, "ecb_class1_swo_win": c1, "dob_haz_viol_win": dz, "dob_hazardous_count_win": haz,
            "hpd_class_c_win": hc, "severe_total_win": sev, "signal_A": bool(haz >= 1 or sev >= 3)}


def load_mn_violations(con, c, lo, hi):
    ecb, w1 = A.ecb_mn(c, lo.strftime("%Y%m%d"), hi.strftime("%Y%m%d"))
    dob, w2 = A.dob_haz_mn(c, lo.strftime("%Y%m%d"), hi.strftime("%Y%m%d"))
    hpd, w3 = A.hpd_c_mn(c, lo.isoformat() + "T00:00:00", hi.isoformat() + "T23:59:59")
    ecb, dob, hpd = normalize_ecb(ecb), normalize_dob(dob), normalize_hpd(hpd)
    ecb["_sid"] = ecb["ecb_violation_number"]
    dob["_sid"] = dob["isn_dob_bis_viol"]
    hpd["_sid"] = "bldg" + hpd["buildingid"].astype(str) + "@" + hpd["novissueddate"].astype(str).str[:10]
    for name, df in [("viol_ecb_mn", ecb), ("viol_dob_haz_mn", dob), ("viol_hpd_c_mn", hpd)]:
        con.execute("CREATE OR REPLACE TABLE %s AS SELECT * FROM df" % name)
    con.execute("CREATE OR REPLACE TABLE pull_params AS SELECT * FROM (VALUES ('ecb_mn_where', ?), ('dob_haz_mn_where', ?), "
                "('hpd_c_mn_where', ?), ('union_lo', ?), ('union_hi', ?)) t(k, v)", [w1, w2, w3, lo.isoformat(), hi.isoformat()])
    return ecb, dob, hpd


def extend_mn_violations(con, c, need_lo):
    """Cover windows that start before the main Manhattan pulls (pull_params.union_lo, set by the primary sample).
    Pulls only the missing slice [need_lo, union_lo - 1 day] for the same three datasets and appends it to the
    viol_* tables; the main pulls are not re-run, so their URLs and rows stay byte-identical. Filings dated before
    union_lo can never fall in a primary-sample window, so primary features are unaffected. Idempotent."""
    pp = dict(con.execute("SELECT k, v FROM pull_params").fetchall())
    union_lo = date.fromisoformat(pp["union_lo"])
    if need_lo >= union_lo:
        return None
    lo, hi = need_lo, union_lo - timedelta(days=1)
    ecb, w1 = A.ecb_mn(c, lo.strftime("%Y%m%d"), hi.strftime("%Y%m%d"), stage="viol_ecb_mn_slice")
    dob, w2 = A.dob_haz_mn(c, lo.strftime("%Y%m%d"), hi.strftime("%Y%m%d"), stage="viol_dob_haz_mn_slice")
    hpd, w3 = A.hpd_c_mn(c, lo.isoformat() + "T00:00:00", hi.isoformat() + "T23:59:59", stage="viol_hpd_c_mn_slice")
    ecb, dob, hpd = normalize_ecb(ecb), normalize_dob(dob), normalize_hpd(hpd)
    ecb["_sid"] = ecb["ecb_violation_number"]
    dob["_sid"] = dob["isn_dob_bis_viol"]
    hpd["_sid"] = "bldg" + hpd["buildingid"].astype(str) + "@" + hpd["novissueddate"].astype(str).str[:10]
    for name, df in [("viol_ecb_mn", ecb), ("viol_dob_haz_mn", dob), ("viol_hpd_c_mn", hpd)]:
        con.execute("DELETE FROM %s WHERE signal_date BETWEEN ? AND ?" % name, [lo, hi])
        con.execute("INSERT INTO %s BY NAME SELECT * FROM df" % name)
    extra = [("slice_lo", lo.isoformat()), ("slice_hi", hi.isoformat()), ("ecb_mn_slice_where", w1),
             ("dob_haz_mn_slice_where", w2), ("hpd_c_mn_slice_where", w3)]
    con.execute("DELETE FROM pull_params WHERE k IN (%s)" % ",".join("'%s'" % k for k, _ in extra))
    for k, v in extra:
        con.execute("INSERT INTO pull_params VALUES (?, ?)", [k, v])
    return {"slice_lo": lo, "slice_hi": hi, "union_lo": union_lo, "n_ecb": len(ecb), "n_dob": len(dob),
            "n_hpd_rows": len(hpd), "n_hpd_c": int(hpd["n"].sum()) if len(hpd) else 0}


def axis_a_distress(con, c, run_id):
    with Stage(con, run_id, "axis_a_distress") as st:
        coh = cohort_frame(con)
        lo, hi_hist, hi = union_bounds(coh)
        ecb, dob, hpd = load_mn_violations(con, c, lo, hi)
        n_null_bbl = int(ecb.bbl.isna().sum() + dob.bbl.isna().sum() + hpd.bbl.isna().sum())
        n_null_date = int(ecb.signal_date.isna().sum() + dob.signal_date.isna().sum() + hpd.signal_date.isna().sum())
        keyrows = coh[["bbl", "win_lo", "win_hi"]].rename(columns={"bbl": "key"})
        keyrows["match"] = keyrows["key"]
        e2, d2, h2 = ecb.rename(columns={"bbl": "m_ecb"}), dob.rename(columns={"bbl": "m_dob"}), hpd.rename(columns={"bbl": "m_hpd"})
        cnt, evid = axis_a_counts(e2.dropna(subset=["m_ecb", "signal_date"]), d2.dropna(subset=["m_dob", "signal_date"]),
                                  h2.dropna(subset=["m_hpd", "signal_date"]), keyrows)
        rows = []
        for _, r in coh.iterrows():
            f = flags_from_counts(cnt.get(r["bbl"], {}))
            f.update({"bbl": r["bbl"], "cohort": r["cohort"], "t0": r["t0"], "win_lo": r["win_lo"], "win_hi": r["win_hi"]})
            rows.append(f)
        fa = pd.DataFrame(rows)
        con.execute("CREATE OR REPLACE TABLE features_axis_a AS SELECT * FROM fa")
        ev = pd.DataFrame(evid)
        if not ev.empty:
            ev = ev.rename(columns={"key": "bbl"}).merge(coh[["bbl", "cohort", "t0", "win_lo", "win_hi"]], on="bbl")
            ev["axis"] = "A"
            ev["via_sibling_bbl"] = None
        con.execute("CREATE OR REPLACE TABLE feature_events AS SELECT bbl, cohort, t0, win_lo, win_hi, axis, component, "
                    "signal_date, n, source_dataset, CAST(source_id AS VARCHAR) AS source_id, CAST(via_sibling_bbl AS VARCHAR) AS via_sibling_bbl FROM ev")
        hit = int(fa.signal_A.sum())
        st.set(records_in=len(ecb) + len(dob) + int(hpd.n.sum()), records_out=len(ev),
               match_rate_pct=100.0 * (fa.severe_total_win > 0).mean(),
               null_rate_pct=100.0 * (n_null_bbl + n_null_date) / max(1, len(ecb) + len(dob) + len(hpd)),
               notes=("Manhattan pulls %s..%s: %d ECB, %d DOB hazardous-type, %d HPD Class C violations (%d building-day rows). "
                      "%d evidence rows fall inside cohort windows; %d/%d cohort buildings have >= 1 window record (match_rate); "
                      "rows lacking a parseable BBL or date: %d (null_rate). signal_A computed for all %d buildings."
                      % (lo, hi, len(ecb), len(dob), int(hpd.n.sum()), len(hpd), len(ev), int((fa.severe_total_win > 0).sum()),
                         len(fa), n_null_bbl + n_null_date, len(fa))))


def capital_features(hist, bbl_obs):
    """hist: legals x master rows (bbl, doc_type, document_amt, rec_date). bbl_obs: dict bbl -> obs date.
    Returns per-bbl B2 features and the evidence rows used."""
    rows, evid = [], []
    for bbl, obs in bbl_obs.items():
        h = hist[(hist.bbl == bbl) & (hist.rec_date <= obs)]
        deeds = h[(h.doc_type == "DEED") & (h.document_amt >= ARMS_LENGTH_MIN)].sort_values("rec_date")
        fin = h[h.doc_type.isin(FIN_TYPES) & (h.document_amt >= ARMS_LENGTH_MIN)].sort_values("rec_date")
        mt = h[(h.doc_type == "MTGE") & (h.document_amt >= ARMS_LENGTH_MIN)].sort_values("rec_date")
        last_deed = deeds.iloc[-1] if len(deeds) else None
        last_fin = fin.iloc[-1] if len(fin) else None
        last_mt = mt.iloc[-1] if len(mt) else None
        hold = (obs - last_deed["rec_date"]).days / 365.25 if last_deed is not None else None
        age = (obs - last_fin["rec_date"]).days / 365.25 if last_fin is not None else None
        age_mt = (obs - last_mt["rec_date"]).days / 365.25 if last_mt is not None else None
        lookback_hold = obs - timedelta(days=round(HOLD_LONG_YEARS * 365.25))
        long_hold = not bool(((deeds.rec_date > lookback_hold) & (deeds.rec_date <= obs)).any())
        refi = age is not None and REFI_LO <= age <= REFI_HI
        refi_mt = age_mt is not None and REFI_LO <= age_mt <= REFI_HI
        rows.append({"bbl": bbl, "obs_date": obs, "hold_years": None if hold is None else round(hold, 3),
                     "hold_censored_since_2009": last_deed is None,
                     "last_deed_date": None if last_deed is None else last_deed["rec_date"],
                     "last_deed_amt": None if last_deed is None else float(last_deed["document_amt"]),
                     "mtge_age_years": None if age is None else round(age, 3),
                     "last_financing_date": None if last_fin is None else last_fin["rec_date"],
                     "last_financing_type": None if last_fin is None else last_fin["doc_type"],
                     "last_financing_amt": None if last_fin is None else float(last_fin["document_amt"]),
                     "mtge_only_age_years": None if age_mt is None else round(age_mt, 3),
                     "refi_wall": bool(refi), "refi_wall_mtge_only": bool(refi_mt), "long_hold": long_hold,
                     "signal_B2": bool(refi or long_hold)})
        if last_deed is not None:
            evid.append({"key": bbl, "component": "last_arms_length_deed", "signal_date": last_deed["rec_date"], "n": 1,
                         "source_dataset": "bnx9-e6tj+8h5j-fqxa", "source_id": last_deed["document_id"]})
        if last_fin is not None:
            evid.append({"key": bbl, "component": "last_financing_event", "signal_date": last_fin["rec_date"], "n": 1,
                         "source_dataset": "bnx9-e6tj+8h5j-fqxa", "source_id": last_fin["document_id"]})
    return pd.DataFrame(rows), evid


def sibling_events(con, c, links, lo, hi):
    """Violation and deed events for every sibling BBL over [lo, hi]. Manhattan siblings come from the
    borough pulls already in the database; other boroughs are pulled by buildingid / BIN / BBL batches."""
    ecb = con.execute("SELECT * FROM viol_ecb_mn").df()
    dob = con.execute("SELECT * FROM viol_dob_haz_mn").df()
    hpd = con.execute("SELECT * FROM viol_hpd_c_mn").df()
    for df in (ecb, dob, hpd):
        df["signal_date"] = pd.to_datetime(df["signal_date"]).dt.date
    sib = links.drop_duplicates("sib_bbl")
    outer = sib[sib.sib_bbl.str[0] != "1"]
    e_o = A.ecb_by_bins(c, outer["sib_bin"].dropna(), lo.strftime("%Y%m%d"), hi.strftime("%Y%m%d"), "viol_ecb_outer_siblings")
    d_o = A.dob_haz_by_bins(c, outer["sib_bin"].dropna(), lo.strftime("%Y%m%d"), hi.strftime("%Y%m%d"), "viol_dob_haz_outer_siblings")
    h_o = A.hpd_c_by_buildings(c, outer["sib_buildingid"].dropna(), lo.isoformat() + "T00:00:00", hi.isoformat() + "T23:59:59",
                               "viol_hpd_c_outer_siblings")
    if not e_o.empty:
        e_o = normalize_ecb(e_o)
        e_o["_sid"] = e_o["ecb_violation_number"]
    if not d_o.empty:
        d_o = normalize_dob(d_o)
        d_o["_sid"] = d_o["isn_dob_bis_viol"]
    if not h_o.empty:
        h_o = normalize_hpd(h_o, boro_col="boroid")
        h_o["_sid"] = "bldg" + h_o["buildingid"].astype(str) + "@" + h_o["novissueddate"].astype(str).str[:10]
    ecb_all = pd.concat([ecb, e_o], ignore_index=True) if not e_o.empty else ecb
    dob_all = pd.concat([dob, d_o], ignore_index=True) if not d_o.empty else dob
    hpd_all = pd.concat([hpd, h_o], ignore_index=True) if not h_o.empty else hpd
    for name, df in [("viol_ecb_outer_siblings", e_o), ("viol_dob_haz_outer_siblings", d_o), ("viol_hpd_c_outer_siblings", h_o)]:
        con.execute("CREATE OR REPLACE TABLE %s AS SELECT * FROM df" % name)

    # deeds: every recording office (acris_master_all) x the Manhattan legals since 2023 and, for siblings in other
    # boroughs, their own legals since 2023 (pulled by BBL batches)
    lgs = [con.execute("SELECT document_id, bbl FROM acris_legals_mn_recent").df()]
    if len(outer):
        lg = A.legals_by_bbls(c, list(outer.sib_bbl), "acris_legals_outer_siblings", since_docid="2023")
        lg["bbl"] = [bbl10(a, b, x) for a, b, x in zip(lg.borough, lg.block, lg.lot)]
        con.execute("CREATE OR REPLACE TABLE acris_legals_outer_siblings AS SELECT * FROM lg")
        lgs.append(lg[["document_id", "bbl"]])
    deeds = sibling_deeds_all_offices(con, pd.concat(lgs, ignore_index=True), set(sib.sib_bbl))
    con.execute("CREATE OR REPLACE TABLE sibling_deeds AS SELECT * FROM deeds")
    return ecb_all, dob_all, hpd_all, deeds


def sibling_deeds_all_offices(con, legals, sib_bbls):
    """ACRIS DEEDs >= $1M from every recording office conveying the given sibling lots. first_report marks the deeds the
    first run could see: office 1 for Manhattan lots, offices 2-5 for lots in other boroughs (that run joined Manhattan
    legals to the office-1 table only and other-borough legals to an office 2-5 pull only)."""
    m = con.execute("SELECT document_id, doc_type, document_amt, rec_date, recorded_office FROM acris_master_all "
                    "WHERE doc_type='DEED' AND document_amt >= %d" % ARMS_LENGTH_MIN).df()
    m["rec_date"] = pd.to_datetime(m["rec_date"]).dt.date
    lg = legals[legals.bbl.isin(sib_bbls)][["document_id", "bbl"]].drop_duplicates()
    deeds = m.merge(lg, on="document_id")
    deeds["first_report"] = (deeds.bbl.str[0] == "1") == (deeds.recorded_office == "1")
    cols = ["document_id", "bbl", "doc_type", "document_amt", "rec_date", "recorded_office", "first_report"]
    return deeds[cols].drop_duplicates(["document_id", "bbl"]).sort_values(["bbl", "rec_date", "document_id"]).reset_index(drop=True)


def b1_features(subjects, links, ecb_all, dob_all, hpd_all, deeds):
    """subjects: DataFrame bbl, win_lo, win_hi (linkage-valid buildings). Returns per-subject B1 features + evidence."""
    pairs = links.merge(subjects[["bbl", "win_lo", "win_hi"]], on="bbl").drop_duplicates(["bbl", "sib_bbl"])
    pairs["key"] = pairs["bbl"] + ">" + pairs["sib_bbl"]
    keyrows = pairs[["key", "win_lo", "win_hi", "sib_bbl", "sib_bin", "sib_buildingid"]].copy()
    # Manhattan sibling events match on BBL; outer-borough events match on BIN (ECB/DOB) and buildingid (HPD)
    kr_e = keyrows.assign(match=np.where(keyrows.sib_bbl.str[0] == "1", keyrows.sib_bbl,
                                         keyrows.sib_bin.map(lambda x: None if pd.isna(x) else "BIN" + str(int(float(x))))))
    kr_h = keyrows.assign(match=np.where(keyrows.sib_bbl.str[0] == "1", keyrows.sib_bbl,
                                         keyrows.sib_buildingid.map(lambda x: None if pd.isna(x) else "HB" + str(int(float(x))))))
    e = ecb_all.copy()
    e["m_ecb"] = np.where(e.bbl.fillna("").str[:1] == "1", e.bbl, e.bin.map(lambda x: None if pd.isna(x) or x == "" else "BIN" + str(int(float(x)))))
    d = dob_all.copy()
    d["m_dob"] = np.where(d.bbl.fillna("").str[:1] == "1", d.bbl, d.bin.map(lambda x: None if pd.isna(x) or x == "" else "BIN" + str(int(float(x)))))
    h = hpd_all.copy()
    h["m_hpd"] = np.where(h.bbl.fillna("").str[:1] == "1", h.bbl, h.buildingid.map(lambda x: None if pd.isna(x) else "HB" + str(int(float(x)))))
    e = e.dropna(subset=["m_ecb", "signal_date"])
    d = d.dropna(subset=["m_dob", "signal_date"])
    h = h.dropna(subset=["m_hpd", "signal_date"])
    cnt_e, ev_e = axis_a_counts(e, d, h.iloc[0:0], kr_e)
    cnt_h, ev_h = axis_a_counts(e.iloc[0:0], d.iloc[0:0], h, kr_h)
    cnt = {}
    for src in (cnt_e, cnt_h):
        for k, v in src.items():
            for comp, n in v.items():
                cnt.setdefault(k, {}).setdefault(comp, 0)
                cnt[k][comp] += n
    evid = ev_e + ev_h
    pairs["sib_signal_A"] = pairs["key"].map(lambda k: flags_from_counts(cnt.get(k, {}))["signal_A"])
    dj = pairs.merge(deeds.rename(columns={"bbl": "sib_bbl"}), on="sib_bbl", how="inner")
    dj = dj[(dj.rec_date >= dj.win_lo) & (dj.rec_date <= dj.win_hi)]
    for _, r in dj.iterrows():
        evid.append({"key": r["key"], "component": "sibling_deed_win", "signal_date": r["rec_date"], "n": 1,
                     "source_dataset": "bnx9-e6tj+8h5j-fqxa", "source_id": r["document_id"]})
    pairs["sib_deed"] = pairs["key"].isin(set(dj["key"]))
    agg = pairs.groupby("bbl").agg(n_siblings=("sib_bbl", "nunique"),
                                   n_siblings_outside_mn=("sib_bbl", lambda s: int((s.str[0] != "1").sum())),
                                   n_sib_distress=("sib_signal_A", "sum"), n_sib_deed=("sib_deed", "sum")).reset_index()
    out = subjects[["bbl"]].merge(agg, on="bbl", how="left").fillna({"n_siblings": 0, "n_siblings_outside_mn": 0,
                                                                     "n_sib_distress": 0, "n_sib_deed": 0})
    out["sibling_distress_win"] = out["n_sib_distress"] > 0
    out["sibling_deed_win"] = out["n_sib_deed"] > 0
    out["signal_B1"] = out["sibling_distress_win"] | out["sibling_deed_win"]
    # keep only sibling-A evidence for siblings whose trigger fired (the evidence for the flag) + all deed rows
    fired = set(pairs.loc[pairs.sib_signal_A, "key"])
    evid = [x for x in evid if x["component"] == "sibling_deed_win" or x["key"] in fired]
    return out, evid, pairs


OFFICE1_COLS = ["bbl", "cohort", "b1_linkage_valid", "sibling_deed_win", "signal_B1", "signal_B", "signal_A_and_B", "hold_years",
                "last_deed_date", "mtge_age_years", "last_financing_date", "refi_wall", "refi_wall_mtge_only", "long_hold",
                "signal_B2", "signal_A_and_B2"]


def master_history(con, table):
    """Deeds and financing events (>= $1M) from acris_master_all (every recording office) or acris_master_mn (office 1)."""
    m = con.execute("SELECT document_id, doc_type, doc_date, rec_date, document_amt, percent_trans FROM %s" % table).df()
    m["rec_date"] = pd.to_datetime(m["rec_date"]).dt.date
    return m


def assemble_features(fa, b2, link, b1):
    f = fa.merge(b2, on="bbl", how="left").merge(link, on="bbl", how="left").merge(b1, on="bbl", how="left")
    f["b1_linkage_valid"] = f["b1_linkage_valid"].fillna(False).astype(bool)
    for col in ["sibling_distress_win", "sibling_deed_win", "signal_B1"]:
        f[col] = f[col].where(f["b1_linkage_valid"], None)
    f["signal_B"] = [None if not v else bool(b1_ or b2_) for v, b1_, b2_ in zip(f.b1_linkage_valid, f.signal_B1, f.signal_B2)]
    f["signal_A_and_B"] = [None if not v else bool(a and b) for v, a, b in zip(f.b1_linkage_valid, f.signal_A, f.signal_B)]
    f["signal_A_and_B2"] = f["signal_A"] & f["signal_B2"]
    return f


def axis_b_sponsor_capital(con, c, run_id):
    with Stage(con, run_id, "axis_b_sponsor_capital") as st:
        coh = cohort_frame(con)
        lo, hi_hist, hi = union_bounds(coh)
        link = con.execute("SELECT bbl, b1_linkage_valid FROM hpd_linkage").df()
        links = con.execute("SELECT * FROM sibling_links").df()
        valid = coh.merge(link, on="bbl")
        valid = valid[valid.b1_linkage_valid]
        ecb_all, dob_all, hpd_all, deeds = sibling_events(con, c, links[links.bbl.isin(set(valid.bbl))], lo, hi_hist)
        b1, ev1, pairs = b1_features(valid, links, ecb_all, dob_all, hpd_all, deeds)
        con.execute("CREATE OR REPLACE TABLE sibling_pairs AS SELECT * FROM pairs")
        # ---- B2: every recording office ----
        lg = con.execute("SELECT document_id, bbl FROM cohort_legals_full").df().drop_duplicates()
        hist = lg.merge(master_history(con, "acris_master_all"), on="document_id")
        obs = {r.bbl: r.t0 - timedelta(days=WIN_NEAR) for r in coh.itertuples()}
        b2, ev2 = capital_features(hist, obs)
        fa = con.execute("SELECT * FROM features_axis_a").df()
        f = assemble_features(fa, b2, link, b1)
        con.execute("CREATE OR REPLACE TABLE features AS SELECT * FROM f")
        # ---- the same features as first reported (office 1 only; outer siblings offices 2-5), for recording_office_fix ----
        b1_0, _e, _p = b1_features(valid, links, ecb_all, dob_all, hpd_all, deeds[deeds.first_report])
        b2_0, _e = capital_features(lg.merge(master_history(con, "acris_master_mn"), on="document_id"), obs)
        f0 = assemble_features(fa, b2_0, link, b1_0)
        con.execute("CREATE OR REPLACE TABLE features_office1 AS SELECT %s FROM f0" % ", ".join(OFFICE1_COLS))
        # evidence rows
        evs = []
        for x in ev1:
            subj, sibb = x["key"].split(">")
            evs.append(dict(x, key=subj, via_sibling_bbl=sibb, axis="B1"))
        for x in ev2:
            evs.append(dict(x, via_sibling_bbl=None, axis="B2"))
        ev = pd.DataFrame(evs).rename(columns={"key": "bbl"})
        ev = ev.merge(coh[["bbl", "cohort", "t0", "win_lo", "win_hi"]], on="bbl")
        ev["source_id"] = ev["source_id"].astype(str)
        con.execute("INSERT INTO feature_events SELECT bbl, cohort, t0, win_lo, win_hi, axis, component, signal_date, n, "
                    "source_dataset, source_id, via_sibling_bbl FROM ev")
        nb = int(valid.shape[0])
        st.set(records_in=len(coh), records_out=len(f), match_rate_pct=100.0 * nb / len(coh),
               null_rate_pct=100.0 * float(f["hold_years"].isna().mean()),
               notes=("B1 on %d linkage-valid buildings (%d sibling pairs, %d unique siblings, %d outside Manhattan; sibling "
                      "deeds found %d). B2 from %d per-BBL ACRIS history rows. match_rate = share of cohort with valid B1 "
                      "linkage; null_rate = share with no arm's-length deed since 2009 (hold censored)."
                      % (nb, len(pairs), pairs.sib_bbl.nunique(), int((pairs.drop_duplicates('sib_bbl').sib_bbl.str[0] != '1').sum()),
                         len(deeds), len(hist))))
