"""Stage 2 - entity resolution: building -> HPD registration -> contacts -> sponsor clusters -> siblings.

Point-in-time guard: HPD publishes only each building's CURRENT registration. For a SOLD building that is
usually the buyer's registration, which would leak post-sale ownership into Axis B1. A SOLD building's
sponsor links are therefore used only when the registration demonstrably predates the sale (its owner
names match the ACRIS grantor on the T0 deed, or no owner name matches the grantee and the registration
was last filed before T0). UNSOLD buildings had no arm's-length deed since 2024-07-01, so their current
registrant is the owner at their pseudo-T0.
"""
import pandas as pd

import acquire as A
from common import MEGA_CLUSTER, Stage, bbl10, jdump, norm_entity, norm_street, norm_text, person_name, ts_to_date


def _owner_names(ct):
    """Normalized owner names on a registration (CorporateOwner / IndividualOwner / JointOwner)."""
    out = []
    for _, r in ct.iterrows():
        if r["type"] == "CorporateOwner" and isinstance(r["corporationname"], str):
            out.append(("corp", norm_entity(r["corporationname"])))
        elif r["type"] in ("IndividualOwner", "JointOwner"):
            toks = set(norm_text("%s %s" % (r["firstname"] if isinstance(r["firstname"], str) else "",
                                             r["lastname"] if isinstance(r["lastname"], str) else "")).split())
            if toks:
                out.append(("person", toks))
    return out


def _name_match(owner_names, acris_names):
    for kind, v in owner_names:
        for a in acris_names:
            if kind == "corp" and v and v == norm_entity(a):
                return True
            if kind == "person" and v and len(v) >= 2 and v <= set(norm_text(a).split()):
                return True
    return False


def hpd_people(g):
    """Readable owner / head officer / managing agent strings from one building's HPD contacts."""
    def s(x):
        return x.strip() if isinstance(x, str) else ""
    corp = sorted({s(x) for x in g.loc[g.type == "CorporateOwner", "corporationname"]} - {""})
    ind = g[g.type.isin(["IndividualOwner", "JointOwner"])]
    people = sorted({person_name(a, b) for a, b in zip(ind["firstname"], ind["lastname"])} - {""})
    ho = g[g.type == "HeadOfficer"]
    heads = sorted({person_name(a, b) for a, b in zip(ho["firstname"], ho["lastname"])} - {""})
    agents = set()
    for _, r in g[g.type == "Agent"].iterrows():
        agents.add(s(r["corporationname"]) or person_name(r["firstname"], r["lastname"]))
    return "; ".join(corp + people), "; ".join(heads), "; ".join(sorted(agents - {""}))


def registration_reflects(owners, seller_names, buyer_names, lastreg, t0):
    """Whose registration is the current HPD filing for a SOLD building? Returns (label, valid_at_T0)."""
    s_match = _name_match(owners, seller_names)
    b_match = _name_match(owners, buyer_names)
    if s_match and not b_match:
        return "SELLER (owner name = ACRIS grantor)", True
    if b_match:
        return "BUYER (owner name = ACRIS grantee)", False
    if lastreg is not None and lastreg < t0:
        return "SELLER (registration last filed before T0; no name match)", True
    return "LIKELY BUYER (registration filed on/after T0; no name match)", False


def contact_keys(ct, own_corp_names):
    """Sponsor keys from one registration's contacts. HeadOfficer: person + business street address.
    Agent (the HPD contact type for the managing agent): agent organization (or the person, when the
    organization is the owner LLC itself) + business street address."""
    keys = []
    for _, r in ct.iterrows():
        addr = norm_street(r["businesshousenumber"], r["businessstreetname"])
        if not addr:
            continue
        if r["type"] == "HeadOfficer":
            nm = person_name(r["firstname"], r["lastname"])
            if nm:
                keys.append(("HeadOfficer", nm, addr))
        elif r["type"] == "Agent":
            org = norm_entity(r["corporationname"]) if isinstance(r["corporationname"], str) else ""
            if org and org not in own_corp_names:
                keys.append(("Agent", org, addr))
            else:
                nm = person_name(r["firstname"], r["lastname"])
                if nm:
                    keys.append(("Agent", nm, addr))
    return keys


LINK_COLS = ["bbl", "own_registrationid", "sibling_registrationid", "via_key", "key_type"]


def linkage_rows(r, ct, sellers, buyers, sold_label):
    """One row per building with an HPD registration: which owner the current registration reflects and whether
    its sponsor links may be used at T0 (registration_reflects for sold buildings; controls had no arm's-length
    deed since 2024-07-01, so their current registrant is the owner at their pseudo-T0)."""
    rows = []
    for (bbl, cohort, t0, doc), g in r.groupby(["bbl", "cohort", "t0", "document_id"], dropna=False):
        regids = sorted(set(g["registrationid"]))
        cts = ct[ct.registrationid.isin(regids)]
        owners = _owner_names(cts)
        lastreg = max([d for d in (ts_to_date(x) for x in g["lastregistrationdate"]) if d is not None], default=None)
        if cohort == sold_label:
            reflects, valid = registration_reflects(owners, sellers.get(doc, []), buyers.get(doc, []), lastreg, t0)
        else:
            reflects, valid = "CURRENT OWNER = OWNER AT T0 (no arm's-length deed since 2024-07-01)", True
        rows.append({"bbl": bbl, "cohort": cohort, "registration_ids": ",".join(str(x) for x in regids),
                     "lastregistrationdate": lastreg, "registration_reflects": reflects, "b1_linkage_valid": valid,
                     "n_contacts": len(cts)})
    return pd.DataFrame(rows)


def valid_registrations(allc):
    out = set()
    for _, lr in allc[allc.b1_linkage_valid].iterrows():
        for rid in str(lr["registration_ids"]).split(","):
            out.add(int(rid))
    return out


def sponsor_keys(ct, regids, reg_to_bbl):
    keyrows = []
    for rid in sorted(regids):
        cts = ct[ct.registrationid == rid]
        own_corp = {norm_entity(x) for x in cts.loc[cts.type == "CorporateOwner", "corporationname"].dropna()}
        for ktype, name, addr in contact_keys(cts, own_corp):
            keyrows.append({"registrationid": rid, "key_type": ktype, "name": name, "addr": addr,
                            "sponsor_key": "%s|%s|%s" % (ktype, name, addr)})
    keys = pd.DataFrame(keyrows, columns=["registrationid", "key_type", "name", "addr", "sponsor_key"]).drop_duplicates()
    keys["bbl"] = keys["registrationid"].map(reg_to_bbl)
    return keys


def search_terms(vc):
    """Raw upper-cased strings the citywide search looks up: HeadOfficer last names; Agent last names; Agent organizations."""
    ho_last = sorted({str(x).upper() for x in vc.loc[vc.type == "HeadOfficer", "lastname"].dropna()})
    ag = vc[vc.type == "Agent"]
    ag_corp = sorted({str(x).upper() for x in ag["corporationname"].dropna()})
    ag_last = sorted({str(x).upper() for x in ag["lastname"].dropna()})
    return ho_last, ag_last, ag_corp


def search_keys(sib):
    """Sponsor keys of every registration the citywide search returned (Agent: organization key and person key)."""
    srows = []
    for _, x in sib.iterrows():
        addr = norm_street(x["businesshousenumber"], x["businessstreetname"])
        if not addr:
            continue
        if x["type"] == "HeadOfficer":
            nm = person_name(x["firstname"], x["lastname"])
            if nm:
                srows.append((x["registrationid"], "HeadOfficer", nm, addr))
        else:
            org = norm_entity(x["corporationname"]) if isinstance(x["corporationname"], str) else ""
            if org:
                srows.append((x["registrationid"], "Agent", org, addr))
            nm = person_name(x["firstname"], x["lastname"])
            if nm:
                srows.append((x["registrationid"], "Agent", nm, addr))
    sk = pd.DataFrame(srows, columns=["registrationid", "key_type", "name", "addr"]).drop_duplicates()
    sk["sponsor_key"] = sk["key_type"] + "|" + sk["name"] + "|" + sk["addr"]
    return sk


def cluster_table(keys, sk):
    """Cluster size by exact key and by name at any address (catches one manager registered under several address
    spellings); clusters over MEGA_CLUSTER buildings by either count are quarantined."""
    cohort_keys = set(keys["sponsor_key"])
    members = sk[sk.sponsor_key.isin(cohort_keys)][["sponsor_key", "key_type", "name", "addr", "registrationid"]]
    members = pd.concat([members, keys[["sponsor_key", "key_type", "name", "addr", "registrationid"]]]).drop_duplicates()
    size_key = members.groupby("sponsor_key")["registrationid"].nunique().rename("n_buildings_key")
    name_only = sk.groupby(["key_type", "name"])["registrationid"].nunique().rename("n_buildings_name_any_address").reset_index()
    cl = members.drop_duplicates("sponsor_key")[["sponsor_key", "key_type", "name", "addr"]].merge(
        size_key.reset_index(), on="sponsor_key").merge(name_only, on=["key_type", "name"], how="left")
    cl["n_buildings_name_any_address"] = cl["n_buildings_name_any_address"].fillna(0).astype(int)
    cl["is_mega"] = (cl["n_buildings_key"] > MEGA_CLUSTER) | (cl["n_buildings_name_any_address"] > MEGA_CLUSTER)
    return cl, members


def link_siblings(keys, cl, members):
    """Every other registration that shares a non-quarantined key with a subject registration."""
    ok_keys = set(cl.loc[~cl.is_mega, "sponsor_key"])
    mem_ok = members[members.sponsor_key.isin(ok_keys)]
    links = []
    for _, k in keys[keys.sponsor_key.isin(ok_keys)].iterrows():
        for rid in mem_ok.loc[mem_ok.sponsor_key == k["sponsor_key"], "registrationid"]:
            if int(rid) != int(k["registrationid"]):
                links.append({"bbl": k["bbl"], "own_registrationid": int(k["registrationid"]),
                              "sibling_registrationid": int(rid), "via_key": k["sponsor_key"], "key_type": k["key_type"]})
    return pd.DataFrame(links, columns=LINK_COLS)


def attach_sibling_bbls(links, allregs):
    """Map each sibling registration to its building (BBL, HPD building id, BIN, borough); drop unmappable rows and
    links back to the subject's own lot."""
    allregs = allregs.copy()
    allregs["sib_bbl"] = [bbl10(a, b, x) for a, b, x in zip(allregs.boroid, allregs.block, allregs.lot)]
    links = links.merge(allregs[["registrationid", "sib_bbl", "buildingid", "bin", "boroid"]].rename(
        columns={"registrationid": "sibling_registrationid", "buildingid": "sib_buildingid", "bin": "sib_bin", "boroid": "sib_boroid"}),
        on="sibling_registrationid", how="left")
    return links[links.sib_bbl.notna() & (links.sib_bbl != links.bbl)]


def hpd_entity_resolution(con, c, run_id):
    with Stage(con, run_id, "hpd_entity_resolution") as st:
        coh = con.execute("SELECT bbl, cohort, t0, document_id FROM cohort").df()
        coh["t0"] = pd.to_datetime(coh["t0"]).dt.date
        regs = con.execute("SELECT * FROM hpd_registrations_mn").df()
        r = regs.merge(coh, on="bbl", how="inner")
        ct = A.hpd_contacts_by_regs(c, r["registrationid"], "hpd_contacts_cohort")
        ct["registrationid"] = ct["registrationid"].astype(int)
        r["registrationid"] = r["registrationid"].astype(int)
        con.execute("CREATE OR REPLACE TABLE hpd_contacts_cohort AS SELECT * FROM ct")

        # ---- ACRIS Parties for every SOLD deed (seller = party_type 1, buyer = party_type 2) ----
        sold_docs = sorted(set(coh.loc[coh.cohort == "SOLD", "document_id"].dropna()))
        pa = A.parties_by_docids(c, sold_docs, "acris_parties_sold")
        con.execute("CREATE OR REPLACE TABLE acris_parties_sold AS SELECT * FROM pa")
        sellers = pa[pa.party_type == "1"].groupby("document_id")["name"].apply(list).to_dict()
        buyers = pa[pa.party_type == "2"].groupby("document_id")["name"].apply(list).to_dict()

        link = linkage_rows(r, ct, sellers, buyers, sold_label="SOLD")
        allc = coh[["bbl", "cohort"]].merge(link, on=["bbl", "cohort"], how="left")
        allc["hpd_registered"] = allc["registration_ids"].notna()
        allc["b1_linkage_valid"] = allc["b1_linkage_valid"].fillna(False).astype(bool)
        allc["registration_reflects"] = allc["registration_reflects"].fillna("NO HPD REGISTRATION")
        con.execute("CREATE OR REPLACE TABLE hpd_linkage AS SELECT * FROM allc")

        # ---- sponsor keys for linkage-valid buildings ----
        valid_regs = valid_registrations(allc)
        keys = sponsor_keys(ct, valid_regs, dict(zip(r["registrationid"], r["bbl"])))

        # ---- citywide sibling search (case-insensitive server-side match on the raw strings) ----
        ho_last, ag_last, ag_corp = search_terms(ct[ct.registrationid.isin(valid_regs)])
        found = []
        found.append(_search(c, "HeadOfficer", ho_last, []))
        found.append(_search(c, "Agent", ag_last, ag_corp))
        sib = pd.concat(found, ignore_index=True).drop_duplicates("registrationcontactid")
        sib["registrationid"] = sib["registrationid"].astype(int)
        con.execute("CREATE OR REPLACE TABLE hpd_contacts_sibling_search AS SELECT * FROM sib")

        # keys for every registration found by the search; owner names of found registrations are unknown without
        # another pull; for Agent org keys they are only needed to detect self-management, resolved on the cohort side.
        sk = search_keys(sib)
        cl, members = cluster_table(keys, sk)
        con.execute("CREATE OR REPLACE TABLE sponsor_clusters AS SELECT * FROM cl")
        mega = cl[cl.is_mega].sort_values("n_buildings_key", ascending=False)
        con.execute("CREATE OR REPLACE TABLE high_cardinality_managers AS SELECT * FROM mega")
        con.execute("CREATE OR REPLACE TABLE sponsor_keys_cohort AS SELECT * FROM keys")

        # ---- sibling links (non-mega clusters only) ----
        links = link_siblings(keys, cl, members)
        # map sibling registrations to buildings: Manhattan from the borough pull, others by registrationid batches
        mn = regs.copy()
        mn["registrationid"] = mn["registrationid"].astype(int)
        sib_ids = set(links["sibling_registrationid"])
        known = set(mn["registrationid"])
        other_ids = sorted(sib_ids - known)
        other = A.hpd_regs_by_ids(c, other_ids, "hpd_registrations_siblings") if other_ids else mn.iloc[0:0]
        other["registrationid"] = other["registrationid"].astype(int)
        con.execute("CREATE OR REPLACE TABLE hpd_registrations_siblings AS SELECT * FROM other")
        links = attach_sibling_bbls(links, pd.concat([mn, other], ignore_index=True))
        con.execute("CREATE OR REPLACE TABLE sibling_links AS SELECT * FROM links")

        n_cohort = len(allc)
        n_reg = int(allc["hpd_registered"].sum())
        n_valid = int(allc["b1_linkage_valid"].sum())
        per_b = links.groupby("bbl")["sib_bbl"].nunique()
        multi = int((per_b > 0).sum())
        st.set(records_in=n_cohort, records_out=n_valid, match_rate_pct=100.0 * n_reg / n_cohort,
               null_rate_pct=100.0 * (1 - n_reg / n_cohort),
               notes=("HPD registration coverage %d/%d cohort BBLs (%.1f%%); B1-valid linkage %d (SOLD %d of %d registered; "
                      "UNSOLD %d). %d contacts; %d sponsor keys; citywide search found %d contacts on %d registrations; "
                      "%d clusters, %d quarantined as > %d buildings; %d cohort buildings link to >= 1 sibling "
                      "(%d unique sibling BBLs, %d outside Manhattan)."
                      % (n_reg, n_cohort, 100.0 * n_reg / n_cohort, n_valid,
                         int(allc[(allc.cohort == 'SOLD') & allc.b1_linkage_valid].shape[0]),
                         int(allc[(allc.cohort == 'SOLD') & allc.hpd_registered].shape[0]),
                         int(allc[(allc.cohort == 'UNSOLD') & allc.b1_linkage_valid].shape[0]),
                         len(ct), len(keys), len(sib), sib["registrationid"].nunique(), len(cl), int(cl.is_mega.sum()),
                         MEGA_CLUSTER, multi, links["sib_bbl"].nunique(),
                         int((links.drop_duplicates("sib_bbl")["sib_bbl"].str[0] != "1").sum()))))


def _search(c, ctype, lastnames, corpnames, stage="hpd_contacts_sibling_search", batch_size=40, max_url=None):
    """Case-insensitive search of HPD contacts by last name / organization name (`batch_size` terms per call, or as
    many as fit in max_url characters when max_url is given)."""
    from common import DS, R
    out = []
    terms = [("upper(lastname)", n) for n in lastnames] + [("upper(corporationname)", n) for n in corpnames]

    def params(batch):
        ors = []
        for field in ("upper(lastname)", "upper(corporationname)"):
            vals = [v for f, v in batch if f == field]
            if vals:
                ors.append("%s in(%s)" % (field, ",".join("'%s'" % v.replace("'", "''") for v in vals)))
        where = "type='%s' AND (%s)" % (ctype, " OR ".join(ors))
        return {"$select": ",".join(A.CONTACT_COLS), "$where": where, "$order": ":id"}
    batches = (A.url_batches(terms, params, R % DS["hpd_contacts"], max_url) if max_url
               else [terms[i:i + batch_size] for i in range(0, len(terms), batch_size)])
    for batch in batches:
        out += c.soql_all(R % DS["hpd_contacts"], params(batch), stage, page=50000)
    return A._df(out, A.CONTACT_COLS)
