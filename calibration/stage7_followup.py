"""Stage 7 - post-hoc follow-up, pre-registered in PREREGISTRATION.md Addendum A (commit 7e99860).

Question (Jake, 2026-12-14): the primary B1 test went the "wrong" way (0.48x). Could a sibling SALE mean the sponsor
has cash, so it is LESS likely to sell this building? Hypothesis H-S: lift < 1.

Held-out sample only: the 437 SOLD buildings outside the primary sample and their 583 matched controls (same windows,
same pseudo-T0s). Linkage, sponsor keys, the citywide search, cluster sizing, the > 50-building quarantine and the
sibling-to-building mapping are the Stage 2 functions, unchanged. Trigger `sibling_sale_win`: a sibling has an ACRIS
DEED >= $1M recorded in [T0-545d, T0-180d]. Sibling violations are not used. Nothing here touches the primary B1
verdict.

Recording-office correction (2026-12-14): sibling deeds come from acris_master_all (every ACRIS recording office). The
run first reported read Manhattan sibling deeds from office 1 only and other-borough sibling deeds from offices 2-5 only;
followup_features_office1 keeps those flags so Stage 8 can show the result both ways.

What was already in the database when Addendum A was committed (pulled for the CRM file, commit bfcc56f): the HPD
contacts of the held-out SOLD buildings' current registrations and the ACRIS Parties of their T0 deeds. Everything
that decides the trigger (controls' contacts, the citywide search for held-out names, sibling registrations, sibling
deeds, deed parties) is pulled here, after the addendum.
"""
import numpy as np
import pandas as pd

import acquire as A
from common import Stage, bbl10
from stage2_entities import (_name_match, _owner_names, _search, attach_sibling_bbls, cluster_table, link_siblings,
                             linkage_rows, search_keys, search_terms, sponsor_keys, valid_registrations)
from stage3_features import sibling_deeds_all_offices
from stage4_stats import table_stats, two_by_two

# ---- Addendum A decision rule (fixed and committed before the data below was pulled) ----
SUPPORT_LIFT = 0.40          # mirror image of the 2.5x pass bar
ALPHA = 0.05
MIN_N = 10                   # linkage-valid held-out SOLD buildings, and triggered buildings (a + c)
MAX_URL = 3500               # request-size cap for the batched pulls below (pure HTTP batching; no effect on results)

TRIGGERS = [
    ("H_S", "Sibling sale in window (any linked sibling, deed >= $1M)", "sibling_sale_win"),
    ("H_S_sponsor_sold", "Sibling sale in window, sponsor on the selling side", "sibling_sale_by_sponsor_win"),
]


def followup_verdict(s, n_valid_sold):
    if n_valid_sold < MIN_N or s["n_triggered"] < MIN_N:
        return "NOT TESTABLE"
    if s["lift"] <= SUPPORT_LIFT and s["fisher_p"] < ALPHA:
        return "SUPPORTED"
    if s["lift"] < 1 and s["fisher_p"] < ALPHA:
        return "DIRECTION CONFIRMED, WEAK"
    return "NOT SUPPORTED"


def deed_side(owners, grantors, grantees):
    """Addendum A: 'sponsor sold' = an owner name on the sibling's current HPD registration matches a grantor and none
    matches a grantee; 'sponsor bought' = an owner name matches a grantee; otherwise 'unclear' (Stage 2 name match)."""
    if _name_match(owners, grantees):
        return "sponsor bought"
    if _name_match(owners, grantors):
        return "sponsor sold"
    return "unclear"


def _ints(df, col="registrationid"):
    df = df.copy()
    df[col] = df[col].astype(int) if len(df) else df[col]
    return df


def followup_sibling_sale(con, c, run_id):
    with Stage(con, run_id, "followup_sibling_sale") as st:
        coh = con.execute("SELECT bbl, cohort, t0, win_lo, win_hi, document_id FROM holdout_cohort").df()
        for col in ("t0", "win_lo", "win_hi"):
            coh[col] = pd.to_datetime(coh[col]).dt.date
        regs = _ints(con.execute("SELECT * FROM hpd_registrations_mn").df())
        r = regs.merge(coh[["bbl", "cohort", "t0", "document_id"]], on="bbl", how="inner")

        # ---- current HPD contacts: held-out sales' registrations came with the CRM file; the rest are pulled here ----
        known = _ints(pd.concat([con.execute("SELECT * FROM hpd_contacts_cohort").df(),
                                 con.execute("SELECT * FROM hpd_contacts_holdout").df()], ignore_index=True))
        need = sorted(set(r.registrationid) - set(known.registrationid))
        ct_new = _ints(A.hpd_contacts_by_regs(c, need, "hpd_contacts_holdout_controls", batch=200))
        con.execute("CREATE OR REPLACE TABLE hpd_contacts_holdout_controls AS SELECT * FROM ct_new")
        allct = pd.concat([known, ct_new], ignore_index=True).drop_duplicates("registrationcontactid")
        ct = allct[allct.registrationid.isin(set(r.registrationid))]

        # ---- linkage (Stage 2 rule, unchanged) ----
        pa = pd.concat([con.execute("SELECT * FROM acris_parties_sold").df(),
                        con.execute("SELECT * FROM acris_parties_holdout").df()], ignore_index=True)
        sellers = pa[pa.party_type == "1"].groupby("document_id")["name"].apply(list).to_dict()
        buyers = pa[pa.party_type == "2"].groupby("document_id")["name"].apply(list).to_dict()
        link = linkage_rows(r, ct, sellers, buyers, sold_label="SOLD_HOLDOUT")
        allc = coh[["bbl", "cohort"]].merge(link, on=["bbl", "cohort"], how="left")
        allc["hpd_registered"] = allc["registration_ids"].notna()
        allc["b1_linkage_valid"] = allc["b1_linkage_valid"].fillna(False).astype(bool)
        allc["registration_reflects"] = allc["registration_reflects"].fillna("NO HPD REGISTRATION")
        crm = con.execute("SELECT bbl, hpd_registration_reflects FROM crm_handoff WHERE analysis_sample='holdout'").df()
        chk = allc[allc.cohort == "SOLD_HOLDOUT"].merge(crm, on="bbl", how="outer")
        if len(chk) != int((coh.cohort == "SOLD_HOLDOUT").sum()) or (chk.registration_reflects != chk.hpd_registration_reflects).any():
            raise RuntimeError("held-out linkage labels differ from the CRM file's hpd_registration_reflects")
        con.execute("CREATE OR REPLACE TABLE followup_linkage AS SELECT * FROM allc")

        # ---- sponsor keys, then the citywide search for names the primary search did not already cover ----
        valid_regs = valid_registrations(allc)
        keys = sponsor_keys(ct, valid_regs, dict(zip(r["registrationid"], r["bbl"])))
        con.execute("CREATE OR REPLACE TABLE followup_sponsor_keys AS SELECT * FROM keys")
        prim_link = con.execute("SELECT * FROM hpd_linkage").df()
        prim_link["b1_linkage_valid"] = prim_link["b1_linkage_valid"].astype(bool)
        prim_ct = _ints(con.execute("SELECT * FROM hpd_contacts_cohort").df())
        p_terms = search_terms(prim_ct[prim_ct.registrationid.isin(valid_registrations(prim_link))])
        h_terms = search_terms(ct[ct.registrationid.isin(valid_regs)])
        new_ho, new_al, new_ac = [sorted(set(h) - set(p)) for h, p in zip(h_terms, p_terms)]
        found = [_search(c, "HeadOfficer", new_ho, [], stage="hpd_contacts_sibling_search_holdout", max_url=MAX_URL),
                 _search(c, "Agent", new_al, new_ac, stage="hpd_contacts_sibling_search_holdout", max_url=MAX_URL)]
        sib_new = _ints(pd.concat(found, ignore_index=True).drop_duplicates("registrationcontactid"))
        con.execute("CREATE OR REPLACE TABLE hpd_contacts_sibling_search_holdout AS SELECT * FROM sib_new")
        prev = _ints(con.execute("SELECT * FROM hpd_contacts_sibling_search").df())
        sib = pd.concat([prev, sib_new], ignore_index=True).drop_duplicates("registrationcontactid")

        # ---- clusters, quarantine, links (Stage 2 functions) ----
        sk = search_keys(sib)
        cl, members = cluster_table(keys, sk)
        con.execute("CREATE OR REPLACE TABLE followup_sponsor_clusters AS SELECT * FROM cl")
        links = link_siblings(keys, cl, members)
        prev_other = _ints(con.execute("SELECT * FROM hpd_registrations_siblings").df())
        need_ids = sorted(set(links["sibling_registrationid"]) - set(regs.registrationid) - set(prev_other.registrationid))
        other_new = _ints(A.hpd_regs_by_ids(c, need_ids, "hpd_registrations_siblings_holdout", batch=200))
        con.execute("CREATE OR REPLACE TABLE hpd_registrations_siblings_holdout AS SELECT * FROM other_new")
        allregs = pd.concat([regs, prev_other, other_new], ignore_index=True).drop_duplicates("registrationid")
        links = attach_sibling_bbls(links, allregs)
        con.execute("CREATE OR REPLACE TABLE followup_sibling_links AS SELECT * FROM links")

        subj = allc[allc.b1_linkage_valid][["bbl", "cohort"]].merge(coh[["bbl", "t0", "win_lo", "win_hi"]], on="bbl")
        pairs_all = links.merge(subj[["bbl", "win_lo", "win_hi"]], on="bbl")
        pairs = pairs_all.drop_duplicates(["bbl", "sib_bbl"])
        sib_bbls = set(pairs.sib_bbl)

        # ---- sibling deeds >= $1M from every ACRIS recording office (acris_master_all, Stage 1b) x legals since 2023:
        # Manhattan from the Stage 1 table; other boroughs per lot, reusing Stage 3's pull for the lots it covered ----
        outer = sorted(b for b in sib_bbls if b[0] != "1")
        sl = con.execute("SELECT bbl, sib_bbl FROM sibling_links").df()
        covered = set(sl[sl.bbl.isin(set(prim_link.loc[prim_link.b1_linkage_valid, "bbl"])) & (sl.sib_bbl.str[0] != "1")].sib_bbl)
        new_outer = sorted(set(outer) - covered)
        lg_new = A.legals_by_bbls(c, new_outer, "acris_legals_outer_siblings_holdout", since_docid="2023", max_url=MAX_URL)
        lg_new["bbl"] = [bbl10(a, b, x) for a, b, x in zip(lg_new.borough, lg_new.block, lg_new.lot)]
        con.execute("CREATE OR REPLACE TABLE acris_legals_outer_siblings_holdout AS SELECT * FROM lg_new")
        lg = pd.concat([con.execute("SELECT document_id, bbl FROM acris_legals_mn_recent").df(),
                        con.execute("SELECT document_id, bbl FROM acris_legals_outer_siblings").df(),
                        lg_new[["document_id", "bbl"]]], ignore_index=True)
        deeds = sibling_deeds_all_offices(con, lg, sib_bbls)
        con.execute("CREATE OR REPLACE TABLE followup_sibling_deeds_all AS SELECT * FROM deeds")

        # ---- the trigger: a sibling deed recorded inside the subject's window ----
        dj = pairs[["bbl", "sib_bbl", "win_lo", "win_hi"]].merge(deeds.rename(columns={"bbl": "sib_bbl"}), on="sib_bbl", how="inner")
        dj = dj[(dj.rec_date >= dj.win_lo) & (dj.rec_date <= dj.win_hi)].copy()

        # ---- side of each in-window deed (descriptive; Addendum A secondary) ----
        pa_s = A.parties_by_docids(c, sorted(set(dj.document_id)), "acris_parties_sibling_deeds", batch=100)
        con.execute("CREATE OR REPLACE TABLE acris_parties_sibling_deeds AS SELECT * FROM pa_s")
        grantors = pa_s[pa_s.party_type == "1"].groupby("document_id")["name"].apply(list).to_dict()
        grantees = pa_s[pa_s.party_type == "2"].groupby("document_id")["name"].apply(list).to_dict()
        pair_regs = pairs_all.groupby(["bbl", "sib_bbl"])["sibling_registrationid"].apply(lambda s: sorted(set(int(x) for x in s))).to_dict()
        need_o = sorted({rid for k in set(zip(dj.bbl, dj.sib_bbl)) for rid in pair_regs[k]} - set(allct.registrationid))
        ct_o = _ints(A.hpd_contacts_by_regs(c, need_o, "hpd_contacts_sibling_owners", batch=200))
        con.execute("CREATE OR REPLACE TABLE hpd_contacts_sibling_owners AS SELECT * FROM ct_o")
        owner_pool = pd.concat([allct, ct_o], ignore_index=True).drop_duplicates("registrationcontactid")
        sides, owners_txt = [], []
        for b, sb, doc in zip(dj.bbl, dj.sib_bbl, dj.document_id):
            oc = owner_pool[owner_pool.registrationid.isin(pair_regs[(b, sb)])]
            sides.append(deed_side(_owner_names(oc), grantors.get(doc, []), grantees.get(doc, [])))
            owners_txt.append("; ".join(sorted({str(x).strip() for x in oc.loc[oc.type == "CorporateOwner", "corporationname"].dropna()})))
        dj["side"] = sides
        dj["sibling_owner_hpd"] = owners_txt
        dj["grantors"] = [" | ".join(sorted({str(x).strip() for x in grantors.get(d, []) if isinstance(x, str)})) for d in dj.document_id]
        dj["grantees"] = [" | ".join(sorted({str(x).strip() for x in grantees.get(d, []) if isinstance(x, str)})) for d in dj.document_id]
        dj = dj.merge(subj[["bbl", "cohort", "t0"]], on="bbl").sort_values(["bbl", "rec_date", "document_id", "sib_bbl"]).reset_index(drop=True)
        con.execute("CREATE OR REPLACE TABLE followup_sibling_deeds AS SELECT * FROM dj")

        # ---- per-building features ----
        agg = pairs.groupby("bbl").agg(n_siblings=("sib_bbl", "nunique"),
                                       n_siblings_outside_mn=("sib_bbl", lambda s: int((s.str[0] != "1").sum()))).reset_index()
        dd = dj.groupby("bbl").agg(n_sib_deeds_win=("document_id", "nunique"),
                                   n_sponsor_sold=("side", lambda s: int((s == "sponsor sold").sum())),
                                   n_sponsor_bought=("side", lambda s: int((s == "sponsor bought").sum())),
                                   n_side_unclear=("side", lambda s: int((s == "unclear").sum()))).reset_index()
        fe = subj.merge(agg, on="bbl", how="left").merge(dd, on="bbl", how="left")
        for col in ("n_siblings", "n_siblings_outside_mn", "n_sib_deeds_win", "n_sponsor_sold", "n_sponsor_bought", "n_side_unclear"):
            fe[col] = fe[col].fillna(0).astype(int)
        fe["sibling_sale_win"] = fe["n_sib_deeds_win"] > 0
        fe["sibling_sale_by_sponsor_win"] = fe["n_sponsor_sold"] > 0
        fe = fe.sort_values("bbl").reset_index(drop=True)
        con.execute("CREATE OR REPLACE TABLE followup_features AS SELECT * FROM fe")
        # the same flags as first reported (Manhattan siblings: office 1 only; other boroughs: offices 2-5), for Stage 8
        d0 = dj[dj.first_report]
        fe0 = fe[["bbl", "cohort"]].copy()
        fe0["sibling_sale_win"] = fe0.bbl.isin(set(d0.bbl))
        fe0["sibling_sale_by_sponsor_win"] = fe0.bbl.isin(set(d0.loc[d0.side == "sponsor sold", "bbl"]))
        con.execute("CREATE OR REPLACE TABLE followup_features_office1 AS SELECT * FROM fe0")

        # ---- statistics and the pre-registered decision ----
        g = fe.assign(cohort=np.where(fe.cohort == "SOLD_HOLDOUT", "SOLD", "UNSOLD"))
        n_valid_sold = int((g.cohort == "SOLD").sum())
        rows = []
        for tid, label, col in TRIGGERS:
            a, b, c_, d = two_by_two(g, col, "flag")
            if tid == "H_S_sponsor_sold" and a + c_ < MIN_N:
                rows.append({"trigger_id": tid, "trigger": label, "feature_col": col, "a_sold_trig": a, "b_sold_not": b,
                             "c_unsold_trig": c_, "d_unsold_not": d, "n_sold": a + b, "n_unsold": c_ + d, "n_triggered": a + c_,
                             "verdict": "COUNTS ONLY (fewer than %d triggered)" % MIN_N})
                continue
            s = table_stats(a, b, c_, d)
            s.update({"trigger_id": tid, "trigger": label, "feature_col": col, "verdict": followup_verdict(s, n_valid_sold)})
            rows.append(s)
        fs = pd.DataFrame(rows)
        con.execute("CREATE OR REPLACE TABLE followup_stats AS SELECT * FROM fs")

        # ---- evidence rows (axis B1F): every in-window sibling deed, dated, for the anti-lookahead check ----
        ev = dj.merge(subj[["bbl", "win_lo", "win_hi"]], on="bbl", suffixes=("_x", ""))
        ev = pd.DataFrame({"bbl": ev.bbl, "cohort": ev.cohort, "t0": ev.t0, "win_lo": ev.win_lo, "win_hi": ev.win_hi, "axis": "B1F",
                           "component": "sibling_sale_win", "signal_date": ev.rec_date, "n": 1,
                           "source_dataset": "bnx9-e6tj+8h5j-fqxa", "source_id": ev.document_id.astype(str),
                           "via_sibling_bbl": ev.sib_bbl.astype(str)})
        con.execute("DELETE FROM feature_events WHERE axis='B1F'")
        if len(ev):
            con.execute("INSERT INTO feature_events SELECT bbl, cohort, t0, win_lo, win_hi, axis, component, signal_date, n, "
                        "source_dataset, source_id, via_sibling_bbl FROM ev")

        h = fs.set_index("trigger_id").loc["H_S"]
        nreg = allc.groupby("cohort")["hpd_registered"].sum()
        nval = allc.groupby("cohort")["b1_linkage_valid"].sum()
        with_sib = fe[fe.n_siblings > 0].groupby("cohort").size()
        st.set(records_in=len(coh), records_out=len(fe), match_rate_pct=100.0 * len(fe) / len(coh), null_rate_pct=None,
               notes=("Held-out only. Linkage-valid: SOLD %d of %d (%d HPD-registered), controls %d of %d. %d sponsor keys; "
                      "new citywide search terms %d (HeadOfficer %d, Agent name %d, Agent organization %d) found %d contacts; "
                      "%d clusters, %d quarantined as > 50 buildings; %d subjects with >= 1 sibling (SOLD %d, controls %d), "
                      "%d unique sibling lots (%d outside Manhattan). In-window sibling deeds: %d rows on %d deeds "
                      "(sponsor sold %d, sponsor bought %d, unclear %d). H_S: %d/%d SOLD vs %d/%d controls, lift %.2f, p %.4f, %s. "
                      "match_rate = linkage-valid share of the held-out sample."
                      % (int(nval.get("SOLD_HOLDOUT", 0)), int((coh.cohort == "SOLD_HOLDOUT").sum()), int(nreg.get("SOLD_HOLDOUT", 0)),
                         int(nval.get("UNSOLD_HOLDOUT", 0)), int((coh.cohort == "UNSOLD_HOLDOUT").sum()), len(keys),
                         len(new_ho) + len(new_al) + len(new_ac), len(new_ho), len(new_al), len(new_ac), len(sib_new),
                         len(cl), int(cl.is_mega.sum()), int((fe.n_siblings > 0).sum()), int(with_sib.get("SOLD_HOLDOUT", 0)),
                         int(with_sib.get("UNSOLD_HOLDOUT", 0)), len(sib_bbls), len(outer), len(dj), dj.document_id.nunique(),
                         int((dj.side == "sponsor sold").sum()), int((dj.side == "sponsor bought").sum()), int((dj.side == "unclear").sum()),
                         int(h.a_sold_trig), int(h.n_sold), int(h.c_unsold_trig), int(h.n_unsold), float(h.lift), float(h.fisher_p),
                         h.verdict)))
        return fs
