"""Stage 6 - CRM handoff: one file a brokerage can join to its own CRM with no help from this repo.

Rows: every scope-eligible SOLD building (Manhattan C/D/S sales recorded 2025-01-01..2026-10-31, flagged or
not, primary sample and held-out alike) plus the top 30 live-watchlist buildings. Public-record columns are
filled; the CRM columns are left blank for the brokerage. Nothing in this repo is computed from the blank
columns.

Framing rule (Jake, 2026-12-14): the bkrea.com check is reported only as "publicly credited to BKREA: yes/no".
A "no" is never a missed lead: public data cannot separate a lead the firm never saw, one it pitched and
lost, and one it chose to pass on. Separating those three is what the blank columns are for.
"""
from datetime import timedelta

import pandas as pd

import acquire as A
from common import LIVE_LOOKBACK, LIVE_OBS, WIN_FAR, WIN_NEAR, Stage, ts_to_date
from stage1_cohorts import t0_rule
from stage2_entities import _owner_names, hpd_people, registration_reflects
from stage5_live import _transfer_notes, bkrea_match, legal_address, load_bkrea_pages

FILL_IN_COLS = ["crm_property_id", "crm_first_record_date", "date_first_aware", "owner_contacted", "first_owner_contact_date",
                "pitched", "pitch_date", "outcome", "lost_to", "pass_reason", "crm_notes"]

PREFILLED_COLS = [
    "row_type", "bbl", "borough_code", "block", "lot", "address", "zipcode", "bldgclass", "bldgarea_sqft", "residential_units",
    "year_built", "current_owner_pluto",
    "analysis_sample", "sale_date", "sale_date_source", "recorded_date", "sale_price", "acris_document_id",
    "tax_lots_on_deed", "seller_acris", "buyer_acris", "transfer_notes",
    "signal_A_fired", "signal_window_start", "signal_window_end", "signal_date", "days_signal_to_sale",
    "first_filing_in_window", "last_filing_in_window", "hpd_class_c_in_window", "dob_ecb_in_window",
    "dob_hazardous_in_window", "signal_evidence",
    "refi_wall_4_10y", "last_financing_date", "financing_age_years_at_window_end",
    "hpd_owner", "hpd_head_officer", "hpd_managing_agent", "hpd_registration_reflects", "hpd_registration_ids",
    "live_rank", "live_label", "live_notes",
    "publicly_credited_to_bkrea", "bkrea_page_match",
]
ALL_COLS = PREFILLED_COLS + FILL_IN_COLS


def _d(x):
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    if isinstance(x, pd.Timestamp):
        return None if pd.isna(x) else x.date()
    return x


def _s(x):
    """Render any value as CSV text ('' for missing)."""
    if x is None or (isinstance(x, float) and pd.isna(x)) or x is pd.NaT:
        return ""
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, pd.Timestamp):
        return x.date().isoformat()
    if hasattr(x, "isoformat"):
        return x.isoformat()
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x).strip()


def _sev_label(sev):
    return sev.replace("CLASS - ", "Class ") if isinstance(sev, str) else "class n/a"


def first_true_date(filings):
    """Date on which signal_A first became true, counting filings in date order from the window start.
    signal_A = hazardous (ECB Class-1 or stop-work, or a DOB hazardous type) >= 1 OR severe total >= 3."""
    haz = sev = 0
    for f in sorted(filings, key=lambda x: (x["date"], x["text"])):
        haz += f["haz"]
        sev += f["sev"]
        if haz >= 1 or sev >= 3:
            return f["date"]
    return None


def _hist_filings(con):
    """Per-BBL filing list for the 587 SOLD buildings, rebuilt from the Axis A rows of feature_events."""
    ev = con.execute("SELECT bbl, component, signal_date, n, source_dataset, CAST(source_id AS VARCHAR) source_id FROM feature_events "
                     "WHERE axis='A' AND cohort IN ('SOLD', 'SOLD_HOLDOUT')").df()
    ev["signal_date"] = pd.to_datetime(ev["signal_date"]).dt.date
    ecb = con.execute("SELECT CAST(_sid AS VARCHAR) sid, severity, is_swo_text FROM viol_ecb_mn").df().set_index("sid")
    dob = con.execute("SELECT CAST(_sid AS VARCHAR) sid, violation_type_code FROM viol_dob_haz_mn").df().set_index("sid")
    out = {}
    for (bbl, ds, sid, d), g in ev.groupby(["bbl", "source_dataset", "source_id", "signal_date"]):
        comp = dict(zip(g.component, g.n.astype(int)))
        f = {"date": d, "ecb": 0, "hpdc": 0, "haz": 0, "sev": 0}
        if ds == "6bgk-3dad":
            f.update(ecb=comp.get("dob_ecb_count_win", 0), haz=comp.get("ecb_class1_swo_win", 0), sev=comp.get("dob_ecb_count_win", 0))
            sev_, swo = (ecb.loc[sid, "severity"], bool(ecb.loc[sid, "is_swo_text"])) if sid in ecb.index else (None, False)
            f["text"] = "%s ECB %s%s #%s" % (d, _sev_label(sev_), " stop-work" if swo else "", sid)
        elif ds == "3h2n-5cm9":
            k = comp.get("dob_haz_viol_win", 0)
            f.update(haz=k, sev=k)
            code = dob.loc[sid, "violation_type_code"] if sid in dob.index else "type n/a"
            f["text"] = "%s DOB %s #%s" % (d, code, sid)
        elif ds == "wvxf-dwi5":
            k = comp.get("hpd_class_c_win", 0)
            f.update(hpdc=k, sev=k)
            f["text"] = "%s HPD Class C x%d (building %s)" % (d, k, sid.split("@")[0].replace("bldg", ""))
        else:
            raise RuntimeError("unexpected Axis A source %s" % ds)
        f["dobhaz"] = f["haz"] if ds == "3h2n-5cm9" else 0
        f["c1"] = f["haz"] if ds == "6bgk-3dad" else 0
        out.setdefault(bbl, []).append(f)
    return out


def _live_filings(con, bbls, lo, hi):
    """Per-BBL filing list for the live rows: the same three Manhattan tables, filings dated lo..hi."""
    out = {}
    q = ",".join("'%s'" % b for b in sorted(bbls))
    for r in con.execute("SELECT bbl, signal_date, severity, is_class1_swo, is_swo_text, CAST(_sid AS VARCHAR) sid FROM viol_ecb_mn "
                         "WHERE bbl IN (%s) AND signal_date BETWEEN ? AND ?" % q, [lo, hi]).df().itertuples():
        d = _d(r.signal_date)
        out.setdefault(r.bbl, []).append({"date": d, "ecb": 1, "hpdc": 0, "haz": int(bool(r.is_class1_swo)), "sev": 1,
                                          "dobhaz": 0, "c1": int(bool(r.is_class1_swo)),
                                          "text": "%s ECB %s%s #%s" % (d, _sev_label(r.severity), " stop-work" if r.is_swo_text else "", r.sid)})
    for r in con.execute("SELECT bbl, signal_date, violation_type_code, CAST(_sid AS VARCHAR) sid FROM viol_dob_haz_mn "
                         "WHERE bbl IN (%s) AND signal_date BETWEEN ? AND ?" % q, [lo, hi]).df().itertuples():
        d = _d(r.signal_date)
        out.setdefault(r.bbl, []).append({"date": d, "ecb": 0, "hpdc": 0, "haz": 1, "sev": 1, "dobhaz": 1, "c1": 0,
                                          "text": "%s DOB %s #%s" % (d, r.violation_type_code, r.sid)})
    for r in con.execute("SELECT bbl, signal_date, n, buildingid FROM viol_hpd_c_mn WHERE bbl IN (%s) AND signal_date BETWEEN ? AND ?" % q,
                         [lo, hi]).df().itertuples():
        d = _d(r.signal_date)
        out.setdefault(r.bbl, []).append({"date": d, "ecb": 0, "hpdc": int(r.n), "haz": 0, "sev": int(r.n), "dobhaz": 0, "c1": 0,
                                          "text": "%s HPD Class C x%d (building %s)" % (d, int(r.n), r.buildingid)})
    return out


def _signal_cols(fl, win_lo, win_hi):
    fl = sorted(fl, key=lambda x: (x["date"], x["text"]))
    sd = first_true_date(fl)
    return {
        "signal_A_fired": sd is not None, "signal_window_start": win_lo, "signal_window_end": win_hi, "signal_date": sd,
        "first_filing_in_window": fl[0]["date"] if fl else None, "last_filing_in_window": fl[-1]["date"] if fl else None,
        "hpd_class_c_in_window": sum(f["hpdc"] for f in fl), "dob_ecb_in_window": sum(f["ecb"] for f in fl),
        "dob_hazardous_in_window": sum(f["c1"] + f["dobhaz"] for f in fl),
        "signal_evidence": "; ".join(f["text"] for f in fl),
    }


def crm_handoff(con, c, run_id):
    with Stage(con, run_id, "crm_handoff") as st:
        scope = dict(con.execute("SELECT k, v FROM design_params").fetchall())["scope"].split("/")
        pool = con.execute("SELECT * FROM sold_eligible_pool").df()
        pool = pool[pool.prefix.isin(scope)].copy()
        pool["t0"] = pd.to_datetime(pool["t0"]).dt.date
        prim = con.execute("SELECT * FROM cohort WHERE cohort='SOLD'").df()
        ho_bbls = set(con.execute("SELECT bbl FROM holdout_cohort WHERE cohort='SOLD_HOLDOUT'").df()["bbl"])
        pool["analysis_sample"] = ["primary" if b in set(prim.bbl) else ("holdout" if b in ho_bbls else "?") for b in pool.bbl]
        if (pool.analysis_sample == "?").any() or len(set(prim.bbl) - set(pool.bbl)) or len(ho_bbls - set(pool.bbl)):
            raise RuntimeError("primary + holdout SOLD buildings do not partition the scope pool")

        # ---- deed facts (ACRIS Master / Legals already in the database) ----
        m = con.execute("SELECT document_id, doc_date, rec_date FROM acris_master_mn WHERE document_id IN (SELECT document_id FROM sold_eligible_pool)").df()
        m["doc_date"], m["rec_date"] = m["doc_date"].map(_d), m["rec_date"].map(_d)
        pool = pool.merge(m, on="document_id", how="left")
        rule = [t0_rule(a, b) for a, b in zip(pool.doc_date, pool.rec_date)]
        if any(r[0] != t for r, t in zip(rule, pool.t0)):
            raise RuntimeError("T0 rule does not reproduce the pool's T0")
        pool["sale_date_source"] = [("deed document date" if r[1] == "document_date" else "recorded date (document date invalid)") for r in rule]
        lg = con.execute("SELECT * FROM acris_legals_mn_recent WHERE document_id IN (SELECT document_id FROM sold_eligible_pool)").df()
        whole = lg[~((lg.air_rights == "Y") | (lg.subterranean_rights == "Y") | (lg.partial_lot == "P"))]
        n_lots = whole.groupby("document_id")["bbl"].nunique().rename("tax_lots_on_deed").reset_index()
        street = whole.drop_duplicates(["document_id", "bbl"])[["document_id", "bbl", "street_number", "street_name"]]
        pool = pool.merge(n_lots, on="document_id", how="left").merge(street, on=["document_id", "bbl"], how="left")
        chk = prim[["bbl", "n_bbls_on_deed"]].merge(pool[["bbl", "tax_lots_on_deed"]], on="bbl")
        if (chk.n_bbls_on_deed.astype(int) != chk.tax_lots_on_deed.astype(int)).any():
            raise RuntimeError("tax-lot count differs from the primary cohort's")

        # ---- ACRIS Parties: primary deeds were pulled in Stage 2; pull the rest ----
        pa_sold = con.execute("SELECT * FROM acris_parties_sold").df()
        need = sorted(set(pool.document_id) - set(pa_sold.document_id))
        pa_ho = A.parties_by_docids(c, need, "acris_parties_holdout")
        con.execute("CREATE OR REPLACE TABLE acris_parties_holdout AS SELECT * FROM pa_ho")
        pa = pd.concat([pa_sold, pa_ho], ignore_index=True)
        sellers = pa[pa.party_type == "1"].groupby("document_id")["name"].apply(lambda x: sorted(set(x.dropna().str.strip()))).to_dict()
        buyers = pa[pa.party_type == "2"].groupby("document_id")["name"].apply(lambda x: sorted(set(x.dropna().str.strip()))).to_dict()

        # ---- HPD: current registrations and contacts (primary from Stage 2, held-out pulled here) ----
        regs = con.execute("SELECT * FROM hpd_registrations_mn").df()
        regs["registrationid"] = regs["registrationid"].astype(int)
        rp = regs[regs.bbl.isin(set(pool.bbl))]
        ct_c = con.execute("SELECT * FROM hpd_contacts_cohort").df()
        need_regs = sorted(set(rp["registrationid"]) - set(ct_c["registrationid"].astype(int)))
        ct_ho = A.hpd_contacts_by_regs(c, need_regs, "hpd_contacts_holdout")
        con.execute("CREATE OR REPLACE TABLE hpd_contacts_holdout AS SELECT * FROM ct_ho")
        ct = pd.concat([ct_c, ct_ho], ignore_index=True).drop_duplicates("registrationcontactid")
        ct["registrationid"] = ct["registrationid"].astype(int)
        link = con.execute("SELECT bbl, registration_reflects FROM hpd_linkage WHERE cohort='SOLD'").df().set_index("bbl")["registration_reflects"]

        pages = load_bkrea_pages(c)
        spot = con.execute("SELECT bbl, publicly_credited_to_bkrea FROM capture_spotcheck").df().set_index("bbl")["publicly_credited_to_bkrea"]
        feats = pd.concat([con.execute("SELECT bbl, signal_A, refi_wall, mtge_age_years, last_financing_date, dob_ecb_count_win, "
                                       "dob_hazardous_count_win, hpd_class_c_win, win_lo, win_hi FROM features WHERE cohort='SOLD'").df(),
                           con.execute("SELECT bbl, signal_A, refi_wall, mtge_age_years, last_financing_date, dob_ecb_count_win, "
                                       "dob_hazardous_count_win, hpd_class_c_win, win_lo, win_hi FROM holdout_features WHERE cohort='SOLD_HOLDOUT'").df()],
                          ignore_index=True).set_index("bbl")
        pl = con.execute("SELECT * FROM pluto_mn").df().set_index("bbl")
        filings = _hist_filings(con)

        rows, mism = [], []
        for _, r in pool.sort_values("bbl").iterrows():
            b = r["bbl"]
            p = pl.loc[b]
            fx = feats.loc[b]
            win_lo, win_hi = r["t0"] - timedelta(days=WIN_FAR), r["t0"] - timedelta(days=WIN_NEAR)
            if _d(fx.win_lo) != win_lo or _d(fx.win_hi) != win_hi:
                raise RuntimeError("window mismatch for %s" % b)
            sc = _signal_cols(filings.get(b, []), win_lo, win_hi)
            if (sc["signal_A_fired"] != bool(fx.signal_A) or sc["hpd_class_c_in_window"] != int(fx.hpd_class_c_win)
                    or sc["dob_ecb_in_window"] != int(fx.dob_ecb_count_win) or sc["dob_hazardous_in_window"] != int(fx.dob_hazardous_count_win)):
                mism.append(b)
            s_names, b_names = sellers.get(r["document_id"], []), buyers.get(r["document_id"], [])
            g_regs = rp[rp.bbl == b]
            cts = ct[ct.registrationid.isin(set(g_regs.registrationid))]
            owner_hpd, heads, agents = hpd_people(cts)
            if len(g_regs):
                lastreg = max([d for d in (ts_to_date(x) for x in g_regs["lastregistrationdate"]) if d is not None], default=None)
                reflects = registration_reflects(_owner_names(cts), s_names, b_names, lastreg, r["t0"])[0]
            else:
                reflects = "NO HPD REGISTRATION"
            if b in link.index and link[b] != reflects:
                raise RuntimeError("registration_reflects differs from Stage 2 for %s" % b)
            hit_url, _snip = bkrea_match(pages, p["address"], legal_address(r["street_number"], r["street_name"]))
            credited = "yes" if hit_url else "no"
            if b in spot.index and spot[b] != credited:
                raise RuntimeError("public-credit result differs from the spot-check for %s" % b)
            age = fx.mtge_age_years
            row = {
                "row_type": "historical_sale", "bbl": b, "borough_code": b[0], "block": str(int(b[1:6])), "lot": str(int(b[6:10])),
                "address": p["address"], "zipcode": p["zipcode"], "bldgclass": p["bldgclass"], "bldgarea_sqft": p["bldgarea"],
                "residential_units": p["unitsres"], "year_built": p["yearbuilt"] if (p["yearbuilt"] or 0) > 0 else None,
                "current_owner_pluto": p["ownername"],
                "analysis_sample": r["analysis_sample"], "sale_date": r["t0"], "sale_date_source": r["sale_date_source"],
                "recorded_date": r["rec_date"], "sale_price": int(r["document_amt"]), "acris_document_id": r["document_id"],
                "tax_lots_on_deed": int(r["tax_lots_on_deed"]), "seller_acris": " | ".join(s_names), "buyer_acris": " | ".join(b_names),
                "transfer_notes": _transfer_notes(s_names, b_names, {"n_bbls_on_deed": r["tax_lots_on_deed"]}),
                "days_signal_to_sale": (r["t0"] - sc["signal_date"]).days if sc["signal_date"] else None,
                "refi_wall_4_10y": bool(fx.refi_wall), "last_financing_date": _d(fx.last_financing_date),
                "financing_age_years_at_window_end": None if pd.isna(age) else "%.2f" % float(age),
                "hpd_owner": owner_hpd, "hpd_head_officer": heads, "hpd_managing_agent": agents,
                "hpd_registration_reflects": reflects,
                "hpd_registration_ids": ",".join(str(x) for x in sorted(set(g_regs.registrationid))),
                "publicly_credited_to_bkrea": credited, "bkrea_page_match": hit_url,
            }
            row.update(sc)
            rows.append(row)
        if mism:
            raise RuntimeError("signal columns disagree with Stage 3/4b features for %d BBLs: %s" % (len(mism), mism[:5]))

        # ---- live watchlist rows (Exploratory / Unvalidated) ----
        lv = con.execute("SELECT * FROM live_watchlist_top30 ORDER BY rank").df()
        lo, hi = LIVE_OBS - timedelta(days=LIVE_LOOKBACK), LIVE_OBS
        lf = _live_filings(con, set(lv.bbl), lo, hi)
        ctl = con.execute("SELECT * FROM hpd_contacts_live").df()
        ctl["registrationid"] = ctl["registrationid"].astype(int)
        for _, r in lv.iterrows():
            b = r["bbl"]
            p = pl.loc[b]
            sc = _signal_cols(lf.get(b, []), lo, hi)
            if (not sc["signal_A_fired"] or sc["hpd_class_c_in_window"] != int(r["hpd_class_c_win"])
                    or sc["dob_ecb_in_window"] != int(r["dob_ecb_count_win"]) or sc["dob_hazardous_in_window"] != int(r["dob_hazardous_count_win"])):
                raise RuntimeError("live signal columns disagree with the live watchlist for %s" % b)
            g_regs = regs[regs.bbl == b]
            owner_hpd, heads, agents = hpd_people(ctl[ctl.registrationid.isin(set(g_regs.registrationid))])
            if (owner_hpd, heads, agents) != (r["owner_hpd"] or "", r["hpd_head_officer"] or "", r["hpd_managing_agent"] or ""):
                raise RuntimeError("live HPD people differ from the live watchlist for %s" % b)
            row = {
                "row_type": "live_watchlist", "bbl": b, "borough_code": b[0], "block": str(int(b[1:6])), "lot": str(int(b[6:10])),
                "address": p["address"], "zipcode": p["zipcode"], "bldgclass": p["bldgclass"], "bldgarea_sqft": p["bldgarea"],
                "residential_units": p["unitsres"], "year_built": p["yearbuilt"] if (p["yearbuilt"] or 0) > 0 else None,
                "current_owner_pluto": p["ownername"],
                "refi_wall_4_10y": bool(r["exploratory_refi_wall_4_10y"]), "last_financing_date": _d(r["last_financing_event"]),
                "financing_age_years_at_window_end": None if pd.isna(r["financing_age_years"]) else "%.2f" % float(r["financing_age_years"]),
                "hpd_owner": owner_hpd, "hpd_head_officer": heads, "hpd_managing_agent": agents,
                "hpd_registration_reflects": ("CURRENT OWNER (no arm's-length deed since 2024-07-01)" if len(g_regs) else "NO HPD REGISTRATION"),
                "hpd_registration_ids": ",".join(str(x) for x in sorted(set(g_regs.registrationid))),
                "live_rank": int(r["rank"]), "live_label": r["label"], "live_notes": r["flags"],
            }
            row.update(sc)
            rows.append(row)

        out = pd.DataFrame(rows)
        for col in ALL_COLS:
            if col not in out.columns:
                out[col] = None
        hist = out[out.row_type == "historical_sale"].sort_values(["sale_date", "bbl"], ascending=[False, True])
        live = out[out.row_type == "live_watchlist"].sort_values("live_rank")
        out = pd.concat([hist, live], ignore_index=True)[ALL_COLS]
        for col in ALL_COLS:
            out[col] = out[col].map(_s)
        if out["bbl"].duplicated().any():
            raise RuntimeError("a BBL appears twice in the handoff")
        con.execute("CREATE OR REPLACE TABLE crm_handoff AS SELECT * FROM out")

        n_hist = int((out.row_type == "historical_sale").sum())
        n_flag = int(((out.row_type == "historical_sale") & (out.signal_A_fired == "yes")).sum())
        both_names = int(((out.row_type == "historical_sale") & (out.seller_acris != "") & (out.buyer_acris != "")).sum())
        no_hpd = int((out.hpd_registration_ids == "").sum())
        n_yes = int((out.publicly_credited_to_bkrea == "yes").sum())
        st.set(records_in=len(pool) + len(lv), records_out=len(out), match_rate_pct=100.0 * both_names / max(1, n_hist),
               null_rate_pct=100.0 * no_hpd / max(1, len(out)),
               notes=("%d historical sales (%d primary, %d held-out; %d with signal_A) + %d live-watchlist rows. ACRIS Parties pulled for "
                      "%d more deeds and HPD contacts for %d more registrations. match_rate = historical rows with both seller and buyer "
                      "names; null_rate = rows with no HPD registration. Publicly credited to BKREA: %d yes / %d no (historical rows). "
                      "%d CRM columns left blank; nothing is computed from them."
                      % (n_hist, int((out.analysis_sample == "primary").sum()), int((out.analysis_sample == "holdout").sum()), n_flag,
                         len(out) - n_hist, len(need), len(need_regs), n_yes, n_hist - n_yes, len(FILL_IN_COLS))))
