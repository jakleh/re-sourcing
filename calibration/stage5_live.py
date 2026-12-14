"""Stage 5 - (1) public broker-credit spot-check on the strongest-signal SOLD buildings and
(2) the forward-looking live watchlist (observation date 2026-12-14).

Framing rule (Jake, 2026-12-14): the bkrea.com check is reported only as "publicly credited to BKREA:
yes/no". A "no" is never a missed lead: public pages cannot tell apart a lead BKREA never saw, one it
pitched and lost, and one it chose to pass on.
"""
import re
from datetime import timedelta

import numpy as np
import pandas as pd

import acquire as A
from common import (ARMS_LENGTH_MIN, CTRL_DEED_LO, FIN_TYPES, LIVE_LOOKBACK, LIVE_OBS, MEGA_CLUSTER, REFI_HI, REFI_LO,
                    Stage, bbl10, norm_entity, norm_street, norm_text, person_name, ts_to_date)
from stage1_cohorts import pluto_hygiene_flags
from stage2_entities import _search, contact_keys, hpd_people
from stage3_features import flags_from_counts, master_history

BKREA_PAGES = [
    ("https://bkrea.com/", "home"),
    ("https://bkrea.com/the-bkrea-bob-knakal-team-sales", "sales record"),
    ("https://bkrea.com/walk-up-buildings-sales", "sales record"),
    ("https://bkrea.com/elevator-buildings-sales", "sales record"),
    ("https://bkrea.com/portfolio-sales", "sales record"),
    ("https://bkrea.com/user-building-sales", "sales record"),
    ("https://bkrea.com/office-building-sales", "sales record"),
    ("https://bkrea.com/development-site-sales", "sales record"),
    ("https://bkrea.com/conversion-properties", "sales record"),
    ("https://bkrea.com/success-stories", "success stories"),
    ("https://bkrea.com/press", "press"),
    ("https://bkrea.com/listings", "listings"),
    ("https://bkrea.com/insights", "insights (spec-named path)"),
]


def _page_text(html):
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = re.sub(r"&amp;", "&", t)
    t = re.sub(r"&#\d+;|&[a-z]+;", " ", t)
    return t


def _norm_page(t):
    s = norm_text(t)
    s = re.sub(r"\b(\d+)(ST|ND|RD|TH)\b", r"\1", s)
    for pat, rep in [(r"\bSTREET\b", "ST"), (r"\bAVENUE\b", "AVE"), (r"\bEAST\b", "E"), (r"\bWEST\b", "W"),
                     (r"\bPLACE\b", "PL"), (r"\bBOULEVARD\b", "BLVD"), (r"\bROAD\b", "RD")]:
        s = re.sub(pat, rep, s)
    return re.sub(r"\s+", " ", s)


def _addr_patterns(*addrs):
    pats = set()
    for a in addrs:
        a = _norm_page(a or "")
        m = re.match(r"^(\d+)(?: \d+)? (.+)$", a)
        if m:
            pats.add((m.group(1), m.group(2)))
    return pats


def _transfer_notes(sellers, buyers, r):
    notes = []
    allp = " ".join(sellers + buyers).upper()
    if any("REFEREE" in x.upper() for x in sellers):
        notes.append("referee's deed (foreclosure sale)")
    if "FEDERAL NATIONAL MORTGAGE" in allp or "FEDERAL HOME LOAN MORTGAGE" in allp:
        notes.append("GSE party (FNMA/FHLMC): likely foreclosure-related transfer")
    if "HOUSING DEVELOPMENT FUND" in allp or "HDFC" in allp:
        notes.append("HDFC party: affordable-housing recapitalization, not a typical brokered sale")
    try:
        n = int(r["n_bbls_on_deed"])
    except (TypeError, ValueError):
        n = 1
    if n > 1:
        notes.append("deed covers %d tax lots" % n)
    return "; ".join(notes)


def _watch_flags(owner, cls, agent_mega):
    f = []
    o = (owner or "").upper()
    if "HDFC" in o or "HOUSING DEVELOPMENT FUND" in o or re.search(r"\bHD\b", o):
        f.append("HDFC co-op (resale-restricted)")
    if cls in ("C6", "C8", "D0", "D4"):
        f.append("co-op building class")
    if re.search(r"\b(LENDING|BANK|MORTGAGE)\b", o):
        f.append("owner name suggests a lender (possible REO; verify)")
    if agent_mega:
        f.append("linked to a quarantined >50-building manager")
    return "; ".join(f)


def load_bkrea_pages(c):
    """Fetch (or replay from cache) the public bkrea.com pages; return them with normalized text and diagnostics."""
    pages = []
    for url, kind in BKREA_PAGES:
        try:
            html = c.get_text(url, "bkrea_public_pages")
            norm = _norm_page(_page_text(html))
            addr_like = len(re.findall(r"\b\d{1,5}(?: \d{1,5})? (?:E |W )?\d{0,3} ?(?:ST|AVE|PL|BLVD|BROADWAY)\b", norm))
            pages.append({"url": url, "kind": kind, "status": "200", "chars": len(html), "norm": norm,
                          "address_like_strings": addr_like, "third_party_widget_elfsight": "elfsight" in html.lower(),
                          "positive_control_500_columbus_ave": bool(re.search(r"\b500 COLUMBUS AVE\b", norm))})
        except Exception as e:  # noqa: BLE001 - logged, never guessed
            pages.append({"url": url, "kind": kind, "status": str(getattr(e, "status", "error")), "chars": 0, "norm": "",
                          "address_like_strings": 0, "third_party_widget_elfsight": None, "positive_control_500_columbus_ave": False})
    missing = [p["url"] for p in pages if p["status"] != "200"]
    if missing:
        # never report "not credited" from pages that were not read
        raise RuntimeError("bkrea.com page(s) unavailable: %s. The pages are not committed to the repo; run "
                           "`python3 run_calibration.py live` to fetch them." % ", ".join(missing))
    return pages


def legal_address(street_number, street_name):
    return "%s %s" % (street_number or "", street_name or "") if isinstance(street_number, str) else ""


def bkrea_match(pages, address, legal_addr):
    """First (page URL, text snippet) where the PLUTO or ACRIS-legal address appears, else (None, None)."""
    pats = _addr_patterns(address, legal_addr)
    for pg in pages:
        for num, street in sorted(pats):
            m = re.search(r"\b%s(?: \d+)? %s\b" % (re.escape(num), re.escape(street)), pg["norm"])
            if m:
                return pg["url"], pg["norm"][max(0, m.start() - 60): m.end() + 60]
    return None, None


def capture_spotcheck(con, c, run_id):
    with Stage(con, run_id, "capture_spotcheck") as st:
        stats = con.execute("SELECT * FROM calibration_stats WHERE tier='primary'").df()
        best = stats.sort_values(["lift", "trigger_id"], ascending=[False, True]).iloc[0]
        f = con.execute("SELECT f.*, c.address, c.zipcode, c.document_id, c.deed_amt, c.rec_date, c.bldgclass, c.ownername, "
                        "c.street_number, c.street_name, c.n_bbls_on_deed FROM features f JOIN cohort c USING (bbl) WHERE f.cohort='SOLD'").df()
        col = best["feature_col"]
        trig = f[f[col].fillna(False).astype(bool)].copy()
        trig["severity"] = trig["dob_hazardous_count_win"] + trig["severe_total_win"]
        trig = trig.sort_values(["severity", "bbl"], ascending=[False, True]).head(20).reset_index(drop=True)
        ev = con.execute("SELECT * FROM feature_events WHERE axis='A' AND cohort='SOLD'").df()
        pa = con.execute("SELECT * FROM acris_parties_sold").df()
        pages = load_bkrea_pages(c)
        rows = []
        for i, r in trig.iterrows():
            e = ev[ev.bbl == r["bbl"]].sort_values("signal_date")
            sellers = sorted(set(pa[(pa.document_id == r["document_id"]) & (pa.party_type == "1")]["name"]))
            buyers = sorted(set(pa[(pa.document_id == r["document_id"]) & (pa.party_type == "2")]["name"]))
            hit_url, snippet = bkrea_match(pages, r["address"], legal_address(r["street_number"], r["street_name"]))
            t0 = pd.to_datetime(r["t0"]).date()
            sig = "; ".join("%s %s (n=%d)" % (x.component, pd.to_datetime(x.signal_date).date(), x.n) for x in e.itertuples())
            rows.append({
                "rank": i + 1, "bbl": r["bbl"], "address": r["address"], "zipcode": r["zipcode"], "bldgclass": r["bldgclass"],
                "sale_date_t0": t0, "recorded_date": pd.to_datetime(r["rec_date"]).date(), "price": float(r["deed_amt"]),
                "acris_document_id": r["document_id"], "seller_acris_grantor": " | ".join(sellers),
                "buyer_acris_grantee": " | ".join(buyers), "signals_fired": "signal_A",
                "dob_hazardous_count_win": int(r["dob_hazardous_count_win"]), "severe_total_win": int(r["severe_total_win"]),
                "hpd_class_c_win": int(r["hpd_class_c_win"]), "dob_ecb_count_win": int(r["dob_ecb_count_win"]),
                "first_signal_date": pd.to_datetime(e.signal_date.min()).date() if len(e) else None,
                "last_signal_date": pd.to_datetime(e.signal_date.max()).date() if len(e) else None,
                "lead_days_first_signal": (t0 - pd.to_datetime(e.signal_date.min()).date()).days if len(e) else None,
                "lead_days_last_signal": (t0 - pd.to_datetime(e.signal_date.max()).date()).days if len(e) else None,
                "signal_evidence": sig, "also_B2_refi_wall": bool(r["refi_wall"]),
                "transfer_notes": _transfer_notes(sellers, buyers, r),
                "publicly_credited_to_bkrea": "yes" if hit_url else "no",
                "bkrea_match_url": hit_url, "bkrea_match_snippet": snippet,
            })
        out = pd.DataFrame(rows)
        con.execute("CREATE OR REPLACE TABLE capture_spotcheck AS SELECT * FROM out")
        pg = pd.DataFrame([{k: v for k, v in p.items() if k != "norm"} for p in pages])
        con.execute("CREATE OR REPLACE TABLE bkrea_pages AS SELECT * FROM pg")
        n_yes = int((out.publicly_credited_to_bkrea == "yes").sum()) if len(out) else 0
        n_widget = int(sum(1 for p_ in pages if p_.get("third_party_widget_elfsight") and p_.get("address_like_strings", 0) <= 2))
        pos_ctrl = [p_["url"] for p_ in pages if p_.get("positive_control_500_columbus_ave")]
        ok_pages = int((pg.status == "200").sum())
        st.set(records_in=len(trig), records_out=len(out), match_rate_pct=100.0 * n_yes / max(1, len(out)), null_rate_pct=None,
               notes=("Strongest primary trigger by lift: %s. %d SOLD buildings where it fired; top %d by severity checked against %d "
                      "public bkrea.com pages (%d returned 200). Publicly credited to BKREA: %d yes / %d no. A 'no' is not a "
                      "missed lead: public pages cannot separate never-saw / pitched-and-lost / chose-to-pass. %d of the pages render "
                      "their deal lists through a third-party script (Elfsight) whose content is not in the server HTML, so they "
                      "expose no deal addresses to this check. Positive control: the matcher finds BKREA's 500 Columbus Ave on %s."
                      % (best["trigger_id"], int(f[col].fillna(False).astype(bool).sum()), len(out), len(pages), ok_pages, n_yes,
                         len(out) - n_yes, n_widget, ", ".join(pos_ctrl) or "no page")))


def live_watchlist(con, c, run_id):
    with Stage(con, run_id, "live_watchlist") as st:
        stats = con.execute("SELECT * FROM calibration_stats WHERE tier='primary'").df()
        passing = stats[stats.verdict == "PASS"].sort_values("lift", ascending=False)
        nonfail = stats[stats.verdict != "FAIL (KILL)"].sort_values("lift", ascending=False)
        if len(passing):
            chosen, label = passing.iloc[0], "Validated (trigger passed the kill-test)"
        elif len(nonfail):
            chosen, label = nonfail.iloc[0], "Exploratory / Unvalidated"
        else:
            chosen, label = stats[stats.trigger_id == "A"].iloc[0], "Exploratory / Unvalidated"
        if chosen["trigger_id"] != "A":
            raise RuntimeError("live ranking implemented for Axis A; chosen trigger %s needs its own scan" % chosen["trigger_id"])
        lo, hi = LIVE_OBS - timedelta(days=LIVE_LOOKBACK), LIVE_OBS
        p = con.execute("SELECT * FROM pluto_mn").df()
        fl = pluto_hygiene_flags(p)
        u = p[~(fl.is_condo_class | fl.bad_owner | fl.too_big | fl.noncore_class).values].copy()
        scope = dict(con.execute("SELECT k, v FROM design_params").fetchall())["scope"].split("/")
        u = u[u.bldgclass.str[:1].isin(scope)]
        cuts = dict(con.execute("SELECT k, v FROM design_params_ctrl").fetchall())
        u = u[(u.bldgarea >= float(cuts["ctrl_bldgarea_p5"])) & (u.bldgarea <= float(cuts["ctrl_bldgarea_p95"]))]
        n_universe = len(u)
        cohort_bbls = set(con.execute("SELECT bbl FROM cohort").df()["bbl"])
        u = u[~u.bbl.isin(cohort_bbls)]
        # sold since 2024-07-01 under any recording office (the first run read office 1 only: u0 is that universe)
        m = con.execute("SELECT document_id, rec_date, document_amt, recorded_office FROM acris_master_all WHERE doc_type='DEED' "
                        "AND document_amt >= %d" % ARMS_LENGTH_MIN).df()
        m["rec_date"] = pd.to_datetime(m["rec_date"]).dt.date
        l = con.execute("SELECT document_id, bbl FROM acris_legals_mn_recent").df()
        sold_since = m[m.rec_date >= CTRL_DEED_LO].merge(l, on="document_id")
        u0 = u[~u.bbl.isin(set(sold_since.loc[sold_since.recorded_office == "1", "bbl"]))]
        u = u[~u.bbl.isin(set(sold_since.bbl))]
        n_unsold = len(u)
        u0 = u0[~u0["ownertype"].fillna("").isin(["C", "M", "O", "X"])].copy()
        private = ~u["ownertype"].fillna("").isin(["C", "M", "O", "X"])
        u = u[private].copy()
        n_private = len(u)
        removed = sold_since[sold_since.bbl.isin(set(u0.bbl) - set(u.bbl))]

        ecb = con.execute("SELECT * FROM viol_ecb_mn").df()
        dob = con.execute("SELECT * FROM viol_dob_haz_mn").df()
        hpd = con.execute("SELECT * FROM viol_hpd_c_mn").df()
        for df in (ecb, dob, hpd):
            df["signal_date"] = pd.to_datetime(df["signal_date"]).dt.date
        ecb = ecb[(ecb.signal_date >= lo) & (ecb.signal_date <= hi) & ecb.bbl.isin(set(u0.bbl))]
        dob = dob[(dob.signal_date >= lo) & (dob.signal_date <= hi) & dob.bbl.isin(set(u0.bbl))]
        hpd = hpd[(hpd.signal_date >= lo) & (hpd.signal_date <= hi) & hpd.bbl.isin(set(u0.bbl))]
        cnt = {}
        for _, r in ecb.iterrows():
            d = cnt.setdefault(r["bbl"], {})
            d["dob_ecb_count_win"] = d.get("dob_ecb_count_win", 0) + 1
            if r["is_class1_swo"]:
                d["ecb_class1_swo_win"] = d.get("ecb_class1_swo_win", 0) + 1
        for _, r in dob.iterrows():
            d = cnt.setdefault(r["bbl"], {})
            d["dob_haz_viol_win"] = d.get("dob_haz_viol_win", 0) + 1
        for _, r in hpd.iterrows():
            d = cnt.setdefault(r["bbl"], {})
            d["hpd_class_c_win"] = d.get("hpd_class_c_win", 0) + int(r["n"])
        rows = []
        for b, cn in cnt.items():
            fx = flags_from_counts(cn)
            fx["bbl"] = b
            rows.append(fx)
        scan = pd.DataFrame(rows)
        scan = scan[scan.signal_A].copy()
        scan["severity"] = scan["dob_hazardous_count_win"] + scan["severe_total_win"]
        # triggered lots the first run listed that had in fact sold under another recording office (dropped here)
        gone = scan.merge(u0[["bbl", "address"]], on="bbl").merge(
            removed.sort_values(["bbl", "rec_date", "document_id"]).drop_duplicates("bbl", keep="last")[
                ["bbl", "document_id", "rec_date", "document_amt", "recorded_office"]], on="bbl")
        gone = gone[["bbl", "address", "severity", "document_id", "rec_date", "document_amt", "recorded_office"]].sort_values("bbl")
        con.execute("CREATE OR REPLACE TABLE live_scan_office_removed AS SELECT * FROM gone")
        scan = scan.merge(u[["bbl", "address", "zipcode", "bldgclass", "ownername", "ownertype", "bldgarea", "unitsres", "yearbuilt"]], on="bbl")
        scan = scan.sort_values(["severity", "bbl"], ascending=[False, True]).reset_index(drop=True)
        n_trig = len(scan)
        top = scan.head(30).copy()

        # sponsor details for the top 30 (HPD registration -> contacts -> citywide key cardinality)
        regs = con.execute("SELECT * FROM hpd_registrations_mn").df()
        regs["registrationid"] = regs["registrationid"].astype(int)
        r30 = regs[regs.bbl.isin(set(top.bbl))]
        ct = A.hpd_contacts_by_regs(c, r30["registrationid"], "hpd_contacts_live") if len(r30) else pd.DataFrame(columns=A.CONTACT_COLS)
        ct["registrationid"] = ct["registrationid"].astype(int)
        con.execute("CREATE OR REPLACE TABLE hpd_contacts_live AS SELECT * FROM ct")
        keys = []
        for rid, g in ct.groupby("registrationid"):
            own_corp = {norm_entity(x) for x in g.loc[g.type == "CorporateOwner", "corporationname"].dropna()}
            for kt, nm, ad in contact_keys(g, own_corp):
                keys.append({"registrationid": rid, "key_type": kt, "name": nm, "addr": ad, "sponsor_key": "%s|%s|%s" % (kt, nm, ad)})
        keys = pd.DataFrame(keys, columns=["registrationid", "key_type", "name", "addr", "sponsor_key"])
        ho_last = sorted({str(x).upper() for x in ct.loc[ct.type == "HeadOfficer", "lastname"].dropna()})
        ag = ct[ct.type == "Agent"]
        found = pd.concat([_search(c, "HeadOfficer", ho_last, []),
                           _search(c, "Agent", sorted({str(x).upper() for x in ag["lastname"].dropna()}),
                                   sorted({str(x).upper() for x in ag["corporationname"].dropna()}))], ignore_index=True)
        found = found.drop_duplicates("registrationcontactid")
        found["registrationid"] = found["registrationid"].astype(int)
        sk = []
        for _, x in found.iterrows():
            ad = norm_street(x["businesshousenumber"], x["businessstreetname"])
            if not ad:
                continue
            if x["type"] == "HeadOfficer":
                nm = person_name(x["firstname"], x["lastname"])
                if nm:
                    sk.append((x["registrationid"], "HeadOfficer|%s|%s" % (nm, ad)))
            else:
                org = norm_entity(x["corporationname"]) if isinstance(x["corporationname"], str) else ""
                if org:
                    sk.append((x["registrationid"], "Agent|%s|%s" % (org, ad)))
                nm = person_name(x["firstname"], x["lastname"])
                if nm:
                    sk.append((x["registrationid"], "Agent|%s|%s" % (nm, ad)))
        sk = pd.DataFrame(sk, columns=["registrationid", "sponsor_key"]).drop_duplicates()
        sk = pd.concat([sk, keys[["registrationid", "sponsor_key"]]]).drop_duplicates()
        card = sk.groupby("sponsor_key")["registrationid"].nunique().to_dict()
        members = sk.groupby("sponsor_key")["registrationid"].apply(set).to_dict()

        # full ACRIS history for the top 30 (recheck "unsold" and show financing vintage, exploratory)
        lg = A.legals_by_bbls(c, list(top.bbl), "acris_legals_live_top")
        lg["bbl"] = [bbl10(a, b, x) for a, b, x in zip(lg.borough, lg.block, lg.lot)]
        mm = master_history(con, "acris_master_all")
        hist = lg[["document_id", "bbl"]].drop_duplicates().merge(mm, on="document_id")
        # financing vintage as first reported (office 1 only), for the correction note
        h0 = lg[["document_id", "bbl"]].drop_duplicates().merge(master_history(con, "acris_master_mn"), on="document_id")
        f0 = h0[h0.doc_type.isin(FIN_TYPES) & (h0.document_amt >= ARMS_LENGTH_MIN)].groupby("bbl")["rec_date"].max()
        top0 = pd.DataFrame({"bbl": list(top.bbl)})
        top0["last_financing_event"] = top0.bbl.map(f0)
        top0["exploratory_refi_wall_4_10y"] = [bool(pd.notna(x) and REFI_LO <= (LIVE_OBS - x).days / 365.25 <= REFI_HI)
                                               for x in top0.last_financing_event]
        con.execute("CREATE OR REPLACE TABLE live_top30_office1 AS SELECT * FROM top0")

        out = []
        for _, r in top.iterrows():
            rid = r30.loc[r30.bbl == r["bbl"], "registrationid"].tolist()
            g = ct[ct.registrationid.isin(rid)]
            owner_hpd, ho, agent = hpd_people(g)
            bk = keys[keys.registrationid.isin(rid)]
            sib_regs, mega = set(), []
            for kk in bk["sponsor_key"]:
                if card.get(kk, 0) > MEGA_CLUSTER:
                    mega.append("%s (%d bldgs)" % (kk.split("|")[1], card[kk]))
                else:
                    sib_regs |= members.get(kk, set())
            sib_regs -= set(rid)
            h = hist[hist.bbl == r["bbl"]]
            deeds = h[(h.doc_type == "DEED") & (h.document_amt >= ARMS_LENGTH_MIN)].sort_values("rec_date")
            fin = h[h.doc_type.isin(FIN_TYPES) & (h.document_amt >= ARMS_LENGTH_MIN)].sort_values("rec_date")
            last_fin = fin.iloc[-1]["rec_date"] if len(fin) else None
            age = (LIVE_OBS - last_fin).days / 365.25 if last_fin is not None else None
            sold_since = bool((deeds.rec_date >= CTRL_DEED_LO).any())
            ev_rows = []
            for _, x in ecb[ecb.bbl == r["bbl"]].sort_values("signal_date").iterrows():
                ev_rows.append("ECB %s %s (%s)" % (x["signal_date"], x["severity"], str(x["violation_type"]).strip() if isinstance(x["violation_type"], str) else "type n/a"))
            for _, x in dob[dob.bbl == r["bbl"]].sort_values("signal_date").iterrows():
                ev_rows.append("DOB %s %s" % (x["signal_date"], x["violation_type_code"]))
            for _, x in hpd[hpd.bbl == r["bbl"]].sort_values("signal_date").iterrows():
                ev_rows.append("HPD-C %s x%d" % (x["signal_date"], int(x["n"])))
            out.append({
                "bbl": r["bbl"], "address": r["address"], "zipcode": r["zipcode"], "bldgclass": r["bldgclass"],
                "bldgarea": r["bldgarea"], "unitsres": r["unitsres"], "owner_pluto": r["ownername"], "owner_hpd": owner_hpd,
                "hpd_head_officer": ho, "hpd_managing_agent": agent, "hpd_registered": bool(rid),
                "sibling_count_nonmega": len(sib_regs), "mega_manager_links": "; ".join(mega),
                "dob_hazardous_count_win": int(r["dob_hazardous_count_win"]), "dob_ecb_count_win": int(r["dob_ecb_count_win"]),
                "hpd_class_c_win": int(r["hpd_class_c_win"]), "severe_total_win": int(r["severe_total_win"]),
                "severity": int(r["severity"]), "first_filing": min([x.split(" ")[1] for x in ev_rows]) if ev_rows else None,
                "last_filing": max([x.split(" ")[1] for x in ev_rows]) if ev_rows else None,
                "triggered_filings": "; ".join(ev_rows),
                "last_arms_length_deed": deeds.iloc[-1]["rec_date"] if len(deeds) else None,
                "last_financing_event": last_fin, "financing_age_years": None if age is None else round(age, 2),
                "exploratory_refi_wall_4_10y": bool(age is not None and REFI_LO <= age <= REFI_HI),
                "deed_since_2024_07_full_history": sold_since,
                "flags": _watch_flags("%s %s" % (r["ownername"] or "", owner_hpd), r["bldgclass"], bool(mega)),
            })
        out = pd.DataFrame(out)
        out = out[~out.deed_since_2024_07_full_history].reset_index(drop=True)
        out.insert(0, "rank", range(1, len(out) + 1))
        out["label"] = label
        out["ranking_trigger"] = chosen["trigger_id"]
        con.execute("CREATE OR REPLACE TABLE live_watchlist_top30 AS SELECT * FROM out")
        top10 = out.head(10)
        con.execute("CREATE OR REPLACE TABLE live_watchlist AS SELECT * FROM top10")
        sc = scan[["bbl", "address", "severity", "dob_hazardous_count_win", "severe_total_win", "hpd_class_c_win", "dob_ecb_count_win"]]
        con.execute("CREATE OR REPLACE TABLE live_scan_triggered AS SELECT * FROM sc")
        st.set(records_in=n_universe, records_out=len(top10), match_rate_pct=100.0 * n_trig / max(1, n_private),
               null_rate_pct=100.0 * (1 - float(out.head(10)["hpd_registered"].mean())) if len(out) else None,
               notes=("%s. Ranking trigger %s (best non-FAIL primary by lift). Universe: %d C/D/S hygiene lots in the SOLD size band -> "
                      "%d not in a cohort and no DEED >= $1M since 2024-07-01 (any recording office) -> %d private (PLUTO ownertype "
                      "not C/M/O/X). %d fired signal_A on filings dated %s..%s (match_rate); %d more fired but had sold under another "
                      "recording office (live_scan_office_removed). Top 30 got HPD sponsor + full ACRIS history checks."
                      % (label, chosen["trigger_id"], n_universe, n_unsold, n_private, n_trig, lo, hi, len(gone))))
