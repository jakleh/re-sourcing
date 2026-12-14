"""Data acquisition: every Socrata pull the calibration uses, each server-side filtered.

All calls go through CalClient (0.2 s spacing, backoff, 300-call cap, gzip cache). Functions return
pandas DataFrames; nothing here interprets outcomes.
"""
import pandas as pd

from common import DS, R, ARMS_LENGTH_MIN, FIN_TYPES, DOB_HAZ_TYPES

PAGE = 50000


def _df(rows, cols):
    df = pd.DataFrame(rows)
    for col in cols:
        if col not in df.columns:
            df[col] = None
    return df[cols]


def master_mn(c):
    """Manhattan arm's-length deeds (DEED >= $1M, recorded since 2009) and financing events
    (MTGE / M&CON / AGMT >= $1M, recorded since 2014). One borough-wide, server-filtered pull."""
    where = ("recorded_borough=1 AND document_amt>=%d AND ((doc_type='DEED' AND recorded_datetime>='2009-01-01T00:00:00') "
             "OR (doc_type in(%s) AND recorded_datetime>='2014-01-01T00:00:00'))"
             % (ARMS_LENGTH_MIN, ",".join("'%s'" % t for t in FIN_TYPES)))
    cols = ["document_id", "doc_type", "document_date", "document_amt", "recorded_datetime", "percent_trans"]
    rows = c.soql_all(R % DS["master"], {"$select": ",".join(cols), "$where": where, "$order": ":id"}, "acris_master_mn", page=PAGE)
    return _df(rows, cols), where


def legals_mn_recent(c):
    """Manhattan non-condo-unit legals (lot < 1001) for every document whose ID was created 2023-2026.
    ACRIS document IDs begin with their creation date (YYYYMMDD), so this is a date-bounded pull."""
    where = "borough=1 AND lot<1001 AND document_id>='2023' AND document_id<'2027'"
    cols = ["document_id", "borough", "block", "lot", "partial_lot", "air_rights", "subterranean_rights",
            "property_type", "street_number", "street_name"]
    rows = c.soql_all(R % DS["legals"], {"$select": ",".join(cols), "$where": where, "$order": ":id"}, "acris_legals_mn_recent", page=PAGE)
    return _df(rows, cols), where


def legals_by_docids(c, doc_ids, stage):
    cols = ["document_id", "borough", "block", "lot", "partial_lot", "air_rights", "subterranean_rights",
            "property_type", "street_number", "street_name"]
    out = []
    ids = sorted(set(doc_ids))
    for i in range(0, len(ids), 50):
        batch = ids[i:i + 50]
        where = "document_id in(%s)" % ",".join("'%s'" % d for d in batch)
        out += c.soql_all(R % DS["legals"], {"$select": ",".join(cols), "$where": where, "$order": ":id"}, stage, page=PAGE)
    return _df(out, cols)


def legals_by_bbls(c, bbls, stage, since_docid=None):
    """All legals rows (any document) for a list of 10-digit BBLs, 50 BBLs per call, grouped by borough."""
    cols = ["document_id", "borough", "block", "lot", "partial_lot", "air_rights", "subterranean_rights", "property_type"]
    out = []
    by_boro = {}
    for b in sorted(set(bbls)):
        by_boro.setdefault(b[0], []).append(b)
    for boro, lst in sorted(by_boro.items()):
        for i in range(0, len(lst), 50):
            batch = lst[i:i + 50]
            pairs = " OR ".join("(block=%d AND lot=%d)" % (int(b[1:6]), int(b[6:10])) for b in batch)
            where = "borough=%s AND (%s)" % (boro, pairs)
            if since_docid:
                where += " AND document_id>='%s' AND document_id<'2027'" % since_docid
            out += c.soql_all(R % DS["legals"], {"$select": ",".join(cols), "$where": where, "$order": ":id"}, stage, page=PAGE)
    return _df(out, cols)


def master_by_docids(c, doc_ids, stage):
    cols = ["document_id", "doc_type", "document_date", "document_amt", "recorded_datetime", "percent_trans", "recorded_borough"]
    out = []
    ids = sorted(set(doc_ids))
    for i in range(0, len(ids), 50):
        where = "document_id in(%s)" % ",".join("'%s'" % d for d in ids[i:i + 50])
        out += c.soql_all(R % DS["master"], {"$select": ",".join(cols), "$where": where, "$order": ":id"}, stage, page=PAGE)
    return _df(out, cols)


def master_deeds_outer(c, boros, lo, hi):
    """Arm's-length deeds (DEED >= $1M) recorded in [lo, hi] for the given outer boroughs."""
    cols = ["document_id", "doc_type", "document_date", "document_amt", "recorded_datetime", "percent_trans", "recorded_borough"]
    where = ("recorded_borough in(%s) AND doc_type='DEED' AND document_amt>=%d AND recorded_datetime>='%sT00:00:00' "
             "AND recorded_datetime<='%sT23:59:59'" % (",".join(str(b) for b in sorted(boros)), ARMS_LENGTH_MIN, lo, hi))
    rows = c.soql_all(R % DS["master"], {"$select": ",".join(cols), "$where": where, "$order": ":id"}, "acris_master_outer_deeds", page=PAGE)
    return _df(rows, cols), where


def parties_by_docids(c, doc_ids, stage):
    cols = ["document_id", "party_type", "name", "address_1", "address_2", "city", "state", "zip"]
    out = []
    ids = sorted(set(doc_ids))
    for i in range(0, len(ids), 50):
        where = "document_id in(%s)" % ",".join("'%s'" % d for d in ids[i:i + 50])
        out += c.soql_all(R % DS["parties"], {"$select": ",".join(cols), "$where": where, "$order": ":id"}, stage, page=PAGE)
    return _df(out, cols)


def pluto_mn(c):
    cols = ["bbl", "borough", "block", "lot", "address", "zipcode", "bldgclass", "landuse", "ownertype", "ownername",
            "bldgarea", "comarea", "resarea", "retailarea", "officearea", "unitsres", "unitstotal", "numfloors",
            "yearbuilt", "condono", "assesstot", "latitude", "longitude", "version"]
    rows = c.soql_all(R % DS["pluto"], {"$select": ",".join(cols), "$where": "borough='MN'", "$order": ":id"}, "pluto_mn", page=PAGE)
    return _df(rows, cols)


REG_COLS = ["registrationid", "buildingid", "boroid", "housenumber", "lowhousenumber", "highhousenumber", "streetname",
            "zip", "block", "lot", "bin", "lastregistrationdate", "registrationenddate"]


def hpd_regs_mn(c):
    rows = c.soql_all(R % DS["hpd_regs"], {"$select": ",".join(REG_COLS), "$where": "boroid=1", "$order": ":id"}, "hpd_registrations_mn", page=PAGE)
    return _df(rows, REG_COLS)


def hpd_regs_by_ids(c, reg_ids, stage):
    out = []
    ids = sorted(set(int(x) for x in reg_ids))
    for i in range(0, len(ids), 50):
        where = "registrationid in(%s)" % ",".join(str(x) for x in ids[i:i + 50])
        out += c.soql_all(R % DS["hpd_regs"], {"$select": ",".join(REG_COLS), "$where": where, "$order": ":id"}, stage, page=PAGE)
    return _df(out, REG_COLS)


CONTACT_COLS = ["registrationcontactid", "registrationid", "type", "contactdescription", "corporationname", "title",
                "firstname", "middleinitial", "lastname", "businesshousenumber", "businessstreetname",
                "businessapartment", "businesscity", "businessstate", "businesszip"]


def hpd_contacts_by_regs(c, reg_ids, stage):
    out = []
    ids = sorted(set(int(x) for x in reg_ids))
    for i in range(0, len(ids), 50):
        where = "registrationid in(%s)" % ",".join(str(x) for x in ids[i:i + 50])
        out += c.soql_all(R % DS["hpd_contacts"], {"$select": ",".join(CONTACT_COLS), "$where": where, "$order": ":id"}, stage, page=PAGE)
    return _df(out, CONTACT_COLS)


def _q(s):
    return "'%s'" % str(s).replace("'", "''")


def hpd_contacts_by_names(c, ctype, lastnames, corpnames, stage):
    """Citywide sibling search: every contact of `ctype` whose lastname or corporationname is in the lists."""
    out = []
    terms = [("lastname", n) for n in sorted(set(lastnames))] + [("corporationname", n) for n in sorted(set(corpnames))]
    for i in range(0, len(terms), 40):
        batch = terms[i:i + 40]
        ln = [t[1] for t in batch if t[0] == "lastname"]
        cn = [t[1] for t in batch if t[0] == "corporationname"]
        ors = []
        if ln:
            ors.append("lastname in(%s)" % ",".join(_q(x) for x in ln))
        if cn:
            ors.append("corporationname in(%s)" % ",".join(_q(x) for x in cn))
        where = "type='%s' AND (%s)" % (ctype, " OR ".join(ors))
        out += c.soql_all(R % DS["hpd_contacts"], {"$select": ",".join(CONTACT_COLS), "$where": where, "$order": ":id"}, stage, page=PAGE)
    return _df(out, CONTACT_COLS)


def ecb_mn(c, lo_ymd, hi_ymd):
    cols = ["isn_dob_bis_extract", "ecb_violation_number", "bin", "boro", "block", "lot", "issue_date", "severity",
            "violation_type", "violation_description", "section_law_description1", "ecb_violation_status"]
    where = "boro='1' AND issue_date>='%s' AND issue_date<='%s'" % (lo_ymd, hi_ymd)
    rows = c.soql_all(R % DS["ecb"], {"$select": ",".join(cols), "$where": where, "$order": ":id"}, "viol_ecb_mn", page=PAGE)
    return _df(rows, cols), where


def dob_haz_mn(c, lo_ymd, hi_ymd):
    cols = ["isn_dob_bis_viol", "boro", "bin", "block", "lot", "issue_date", "violation_type_code", "violation_number",
            "violation_category"]
    where = "boro='1' AND issue_date>='%s' AND issue_date<='%s' AND violation_type_code in(%s)" % (
        lo_ymd, hi_ymd, ",".join("'%s'" % t for t in DOB_HAZ_TYPES))
    rows = c.soql_all(R % DS["dob"], {"$select": ",".join(cols), "$where": where, "$order": ":id"}, "viol_dob_haz_mn", page=PAGE)
    return _df(rows, cols), where


def hpd_c_mn(c, lo_ts, hi_ts):
    """Manhattan HPD Class C violations aggregated server-side to one row per (building, NOV issue day)."""
    sel = "buildingid, block, lot, novissueddate, count(*) AS n"
    where = "boroid=1 AND class='C' AND novissueddate>='%s' AND novissueddate<='%s'" % (lo_ts, hi_ts)
    rows = c.soql_all(R % DS["hpd_viol"], {"$select": sel, "$where": where, "$group": "buildingid, block, lot, novissueddate",
                                           "$order": "buildingid, novissueddate"}, "viol_hpd_c_mn", page=PAGE)
    return _df(rows, ["buildingid", "block", "lot", "novissueddate", "n"]), where


def hpd_c_by_buildings(c, building_ids, lo_ts, hi_ts, stage):
    out = []
    ids = sorted(set(int(x) for x in building_ids))
    for i in range(0, len(ids), 50):
        where = "class='C' AND novissueddate>='%s' AND novissueddate<='%s' AND buildingid in(%s)" % (
            lo_ts, hi_ts, ",".join(str(x) for x in ids[i:i + 50]))
        out += c.soql_all(R % DS["hpd_viol"], {"$select": "buildingid, boroid, block, lot, novissueddate, count(*) AS n",
                                               "$where": where, "$group": "buildingid, boroid, block, lot, novissueddate",
                                               "$order": "buildingid, novissueddate"}, stage, page=PAGE)
    return _df(out, ["buildingid", "boroid", "block", "lot", "novissueddate", "n"])


def ecb_by_bins(c, bins, lo_ymd, hi_ymd, stage):
    cols = ["isn_dob_bis_extract", "ecb_violation_number", "bin", "boro", "block", "lot", "issue_date", "severity",
            "violation_type", "violation_description", "section_law_description1"]
    out = []
    ids = sorted(set(str(int(float(x))) for x in bins if x is not None and str(x) not in ("", "nan")))
    for i in range(0, len(ids), 50):
        where = "issue_date>='%s' AND issue_date<='%s' AND bin in(%s)" % (lo_ymd, hi_ymd, ",".join("'%s'" % b for b in ids[i:i + 50]))
        out += c.soql_all(R % DS["ecb"], {"$select": ",".join(cols), "$where": where, "$order": ":id"}, stage, page=PAGE)
    return _df(out, cols)


def dob_haz_by_bins(c, bins, lo_ymd, hi_ymd, stage):
    cols = ["isn_dob_bis_viol", "boro", "bin", "block", "lot", "issue_date", "violation_type_code", "violation_number"]
    out = []
    ids = sorted(set(str(int(float(x))) for x in bins if x is not None and str(x) not in ("", "nan")))
    for i in range(0, len(ids), 50):
        where = "issue_date>='%s' AND issue_date<='%s' AND violation_type_code in(%s) AND bin in(%s)" % (
            lo_ymd, hi_ymd, ",".join("'%s'" % t for t in DOB_HAZ_TYPES), ",".join("'%s'" % b for b in ids[i:i + 50]))
        out += c.soql_all(R % DS["dob"], {"$select": ",".join(cols), "$where": where, "$order": ":id"}, stage, page=PAGE)
    return _df(out, cols)
