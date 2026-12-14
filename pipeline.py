"""Retail Anchor Distress Radar: deterministic ingest -> BBL -> PLUTO -> hygiene -> score pipeline.

    python pipeline.py --mode live    # real public APIs (what run_live.sh calls); saves data/raw/
    python pipeline.py --mode replay  # rebuild from data/raw/ with zero network calls
    python pipeline.py --mode mock    # MOCK_OFFLINE synthetic fixture (no network)

Everything lands in radar.duckdb. Every stage is timed and logged to the pipeline_runs table.
No LLM calls, no API keys, no randomness except a fixed-seed permutation test.
"""
import argparse
import json
import math
import os
import random
import re
import statistics
import sys
import time
from datetime import datetime, timezone

import duckdb
import pandas as pd

from http_client import MAX_CALLS, BudgetExhausted, HttpClient, HttpError

HERE = os.path.dirname(os.path.abspath(__file__))
ENDPOINTS = {
    "pluto": "https://data.cityofnewyork.us/resource/64uk-42ks.json",
    "dohmh": "https://data.cityofnewyork.us/resource/43nn-pn8j.json",
    "nys": "https://data.ny.gov/resource/9a8c-vfzj.json",
    "geosearch": "https://geosearch.planninglabs.nyc/v2/search",
}
PREFLIGHT = [
    ("pluto", ENDPOINTS["pluto"], {"$limit": 1}),
    ("dohmh", ENDPOINTS["dohmh"], {"$limit": 1}),
    ("nys", ENDPOINTS["nys"], {"$limit": 1}),
    ("geosearch", ENDPOINTS["geosearch"], {"text": "125 Chambers St Manhattan NY", "size": 1}),
]
# Logical field -> candidate API names. Resolved against the field list the pre-flight call returns
# (X-SODA2-Fields header, else the sample row's keys). Nothing downstream uses a raw guess.
ALIASES = {
    "dohmh": {"camis": ["camis"], "dba": ["dba", "dba_name"], "boro": ["boro", "borough"],
              "building": ["building", "building_number"], "street": ["street", "street_name"],
              "zip": ["zipcode", "zip_code", "postcode"], "inspection_date": ["inspection_date"],
              "latitude": ["latitude"], "longitude": ["longitude"], "bbl": ["bbl"], "bin": ["bin"]},
    "nys": {"county": ["county"], "license": ["license_number", "license"], "entity": ["entity_name"],
            "dba": ["dba_name", "dba"], "street_number": ["street_number"], "street_name": ["street_name"],
            "city": ["city"], "zip": ["zip_code", "zipcode", "postcode"],
            "sqft": ["square_footage", "sq_ft", "square_feet"], "geo": ["georeference", "location", "geocoded_column"]},
    "pluto": {"bbl": ["bbl"], "address": ["address"], "zip": ["postcode", "zipcode", "zip_code"],
              "ownername": ["ownername", "owner_name"], "ownertype": ["ownertype"], "bldgclass": ["bldgclass"],
              "numfloors": ["numfloors"], "unitsres": ["unitsres"], "bldgarea": ["bldgarea"],
              "comarea": ["comarea"], "retailarea": ["retailarea"], "assesstot": ["assesstot"]},
}
OPTIONAL = {"dohmh": {"bin", "zip"}, "nys": {"geo", "city", "zip", "entity"}, "pluto": {"ownertype", "zip"}}

# ---- scoring + hygiene constants (documented in MORNING_BRIEF.md and report.html) ----
SIBLING_RADIUS_MI = 0.25
GEOSEARCH_MIN_CONFIDENCE = 0.8
MEGA_TOWER_SF = 250000
SBUX_PROXY_SF = 2000
W_CONCENTRATION, W_CANNIBALIZATION, W_FIT = 0.50, 0.25, 0.25
CANNIBALIZATION_CAP = 10.0          # 1/miles capped at 10 (a sibling within 0.1 mi scores the max)
PLUTO_BATCH = 100
PERMUTATION_DRAWS, PERMUTATION_SEED = 20000, 42
INSTITUTIONAL_KEYWORDS = [
    # government / public authorities
    "CITY OF NEW YORK", "CITY OF N Y", "NYC ", "N Y C ", "DCAS", "DEPARTMENT OF", "DEPT OF",
    "HOUSING AUTHORITY", "STATE OF NEW YORK", "PEOPLE OF THE STATE", "UNITED STATES", "US POSTAL",
    "U S POSTAL", "PORT AUTHORITY", "METROPOLITAN TRANS", "MTA ", "TRANSIT AUTHORITY",
    "BATTERY PARK CITY AUTH", "ECONOMIC DEVELOPMENT CORP", "DORMITORY AUTHORITY", "URBAN DEVELOPMENT CORP",
    # universities / schools
    "UNIVERSITY", "COLLEGE", "TRUSTEES OF", "BOARD OF EDUCATION", "SCHOOL",
    # hospitals / health systems
    "HOSPITAL", "MEDICAL CENTER", "HEALTH SYSTEM", "HEALTH AND HOSPITALS", "LANGONE", "MOUNT SINAI",
    "MEMORIAL SLOAN", "PRESBYTERIAN",
    # REITs / listed landlords
    "REIT", "REALTY TRUST", "PROPERTIES TRUST", "INVESTMENT TRUST", "SL GREEN", "VORNADO",
    "EMPIRE STATE REALTY", "BOSTON PROPERTIES", "PARAMOUNT GROUP", "BROOKFIELD", "SIMON PROPERTY",
    "ACADIA REALTY", "KIMCO", "FEDERAL REALTY", "REGENCY CENTERS",
]


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def valid_mn_bbl(x):
    """Normalize to a 10-digit Manhattan BBL string or None ('1012650020.00000000' -> '1012650020')."""
    if x is None:
        return None
    s = str(x).strip().split(".")[0]
    return s if re.fullmatch(r"1\d{9}", s) else None


_ABBR = {"ST": "STREET", "AVE": "AVENUE", "AV": "AVENUE", "PL": "PLACE", "BLVD": "BOULEVARD", "RD": "ROAD",
         "DR": "DRIVE", "LN": "LANE", "PKWY": "PARKWAY", "SQ": "SQUARE", "PLZ": "PLAZA", "TER": "TERRACE",
         "W": "WEST", "E": "EAST", "N": "NORTH", "S": "SOUTH"}


def txt(v):
    """Stripped string, or '' for NULL. pandas 3 returns SQL NULL text as NaN (a float), not None."""
    return "" if pd.isna(v) else str(v).strip()


def norm_street(s):
    toks = re.sub(r"[^A-Z0-9 ]", " ", txt(s).upper()).split()
    out = []
    for i, t in enumerate(toks):
        if t == "ST" and i == 0 and len(toks) > 1:
            out.append("SAINT")
            continue
        m = re.fullmatch(r"(\d+)(ST|ND|RD|TH)", t)
        out.append(m.group(1) if m else _ABBR.get(t, t))
    return " ".join(out)


def haversine_mi(lat1, lon1, lat2, lon2):
    r = 3958.7613
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


class Pipeline:
    def __init__(self, mode, db_path, use_cache=False):
        self.mode = mode
        self.run_id = "%s-%s" % (mode, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        if os.path.exists(db_path):
            os.remove(db_path)
        self.con = duckdb.connect(db_path)
        transport = None
        if mode == "mock":
            import mock_fixture
            mock_fixture.write()
            transport = mock_fixture.transport
        self.http = HttpClient(mode, raw_dir=os.path.join(HERE, "data", "raw"), transport=transport,
                               use_cache=use_cache)
        self.fields = {}
        self.types = {}
        self.runs = []
        self.signals = json.load(open(os.path.join(HERE, "corporate_signals.json")))

    # ------------------------------------------------------------------ logging wrapper
    def stage(self, name, fn):
        t0 = time.perf_counter()
        ts = now_utc()
        try:
            res = fn()
            status = res.get("status", "ok")
        except Exception as exc:  # logged, then re-raised: a failed stage must stop the run
            self.runs.append({"run_id": self.run_id, "seq": len(self.runs) + 1, "timestamp": ts, "stage": name, "records_in": None,
                              "records_out": None, "match_rate_pct": None, "null_rate_pct": None,
                              "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
                              "status": "failed", "notes": "%s: %s" % (type(exc).__name__, exc)})
            self._flush_logs()
            raise
        row = {"run_id": self.run_id, "seq": len(self.runs) + 1, "timestamp": ts, "stage": name,
               "records_in": res["records_in"], "records_out": res["records_out"],
               "match_rate_pct": round(res["match_rate_pct"], 2),
               "null_rate_pct": round(res["null_rate_pct"], 2),
               "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
               "status": status, "notes": res.get("notes", "")}
        self.runs.append(row)
        print("[%-14s] %-7s in=%-5s out=%-5s match=%6.2f%% null=%6.2f%% %7.1f ms  %s" % (
            name, status, row["records_in"], row["records_out"], row["match_rate_pct"],
            row["null_rate_pct"], row["duration_ms"], row["notes"][:110]))
        return res

    def _flush_logs(self):
        df = pd.DataFrame(self.runs)
        self.con.execute("CREATE OR REPLACE TABLE pipeline_runs AS SELECT * FROM df")
        hl = pd.DataFrame(self.http.log) if self.http.log else pd.DataFrame(
            columns=["call_no", "ts_utc", "stage", "url", "status", "attempt", "bytes", "duration_ms", "sha256", "error"])
        self.con.execute("CREATE OR REPLACE TABLE http_log AS SELECT * FROM hl")

    def df(self, name, frame):
        frame = frame if len(frame.columns) else pd.DataFrame({"_empty": []})
        self.con.register("_tmp", frame)
        self.con.execute("CREATE OR REPLACE TABLE %s AS SELECT * FROM _tmp" % name)
        self.con.unregister("_tmp")

    def q(self, sql):
        return self.con.execute(sql).df()

    def f(self, src, logical):
        return self.fields[src][logical]

    # ------------------------------------------------------------------ stage 0
    def preflight(self):
        schema_rows, report = [], {}
        for src, url, params in PREFLIGHT:
            data, headers = self.http.get_json(url, params, "preflight", with_headers=True)
            if src == "geosearch":
                feat = (data.get("features") or [{}])[0]
                props = feat.get("properties", {})
                pad = (props.get("addendum") or {}).get("pad") or {}
                report[src] = {"top_level_keys": sorted(data.keys()), "property_keys": sorted(props.keys()),
                               "addendum_pad_keys": sorted(pad.keys()), "sample_bbl": pad.get("bbl"),
                               "sample_borough": props.get("borough"), "sample_confidence": props.get("confidence"),
                               "sample_label": props.get("label")}
                for k in sorted(props.keys()):
                    schema_rows.append((src, "properties." + k, None, json.dumps(props.get(k))[:80]))
                for k in sorted(pad.keys()):
                    schema_rows.append((src, "properties.addendum.pad." + k, None, json.dumps(pad.get(k))[:80]))
                continue
            sample = data[0] if data else {}
            hdr_fields = json.loads(headers.get("X-SODA2-Fields", headers.get("x-soda2-fields", "null")) or "null")
            hdr_types = json.loads(headers.get("X-SODA2-Types", headers.get("x-soda2-types", "null")) or "null")
            fields = hdr_fields or sorted(sample.keys())
            types = dict(zip(hdr_fields, hdr_types)) if hdr_fields and hdr_types else {}
            self.types[src] = types
            resolved, missing = {}, []
            for logical, cands in ALIASES[src].items():
                hit = next((c for c in cands if c in fields), None)
                if hit:
                    resolved[logical] = hit
                elif logical not in OPTIONAL[src]:
                    missing.append("%s (tried %s)" % (logical, cands))
            if missing:
                raise RuntimeError("Schema drift at %s: required fields not found: %s. Fields returned: %s"
                                   % (url, missing, fields))
            self.fields[src] = resolved
            report[src] = {"fields_returned": fields, "types": types, "resolved": resolved,
                           "sample_bbl_raw": sample.get(resolved.get("bbl", "bbl")),
                           "field_list_source": "X-SODA2-Fields header" if hdr_fields else "sample row keys"}
            for k in fields:
                schema_rows.append((src, k, types.get(k), json.dumps(sample.get(k))[:80]))
        os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
        with open(os.path.join(HERE, "logs", "preflight_schema_%s.json" % self.mode), "w") as fh:
            json.dump({"run_id": self.run_id, "mode": self.mode, "checked_utc": now_utc(), "endpoints": report}, fh, indent=1)
        print("PRE-FLIGHT keys/BBL formats (also in logs/preflight_schema_<mode>.json):")
        for src, r in report.items():
            if src == "geosearch":
                print("  geosearch property keys:", r["property_keys"])
                print("  geosearch addendum.pad keys:", r["addendum_pad_keys"], "| sample bbl:", repr(r["sample_bbl"]),
                      "| borough:", r["sample_borough"], "| confidence:", r["sample_confidence"])
            else:
                print("  %s fields (%s): %s" % (src, r["field_list_source"], r["fields_returned"]))
                print("  %s resolved: %s | sample bbl raw: %r | bbl type: %s" % (
                    src, r["resolved"], r["sample_bbl_raw"], self.types[src].get(r["resolved"].get("bbl", ""), "n/a")))
        self.df("preflight_schema", pd.DataFrame(schema_rows, columns=["endpoint", "field", "soda_type", "sample_value"]))
        return {"records_in": 4, "records_out": 4, "match_rate_pct": 100.0, "null_rate_pct": 0.0,
                "notes": "4/4 endpoints answered; field names resolved from live response, not assumed"}

    # ------------------------------------------------------------------ stage 1
    def ingest_dohmh(self):
        F = self.fields["dohmh"]
        cols = [F[k] for k in ["camis", "dba", "boro", "building", "street", "zip", "inspection_date",
                               "latitude", "longitude", "bbl", "bin"] if k in F]
        params = {"$select": ",".join(cols),
                  "$where": "upper(%s)='MANHATTAN' AND upper(%s) like '%%STARBUCKS%%'" % (F["boro"], F["dba"]),
                  "$order": "%s,%s" % (F["camis"], F["inspection_date"]), "$limit": 50000}
        rows, offset = [], 0
        while True:
            page = self.http.get_json(ENDPOINTS["dohmh"], dict(params, **({"$offset": offset} if offset else {})), "ingest_dohmh")
            rows.extend(page)
            if len(page) < 50000:
                break
            offset += 50000
        raw = pd.DataFrame(rows).astype("string")
        inv = {v: k for k, v in F.items()}
        raw = raw.rename(columns=inv)
        for k in ["zip", "bin", "bbl", "latitude", "longitude", "building", "street"]:
            if k not in raw.columns:
                raw[k] = pd.NA
        self.df("raw_dohmh", raw)
        self.con.execute(r"""
            CREATE OR REPLACE TABLE starbucks_dohmh AS
            SELECT camis, dba, building, street, zip, CAST(substr(inspection_date, 1, 10) AS DATE) AS last_inspection_date,
                   NULLIF(TRY_CAST(latitude AS DOUBLE), 0) AS lat, NULLIF(TRY_CAST(longitude AS DOUBLE), 0) AS lon,
                   bbl AS bbl_raw, bin, n_rows
            FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY camis ORDER BY inspection_date DESC, building, street) AS rn,
                         COUNT(*) OVER (PARTITION BY camis) AS n_rows
                  FROM raw_dohmh WHERE regexp_matches(upper(dba), '\bSTARBUCKS\b'))
            WHERE rn = 1 ORDER BY camis""")
        sb = self.q("SELECT * FROM starbucks_dohmh")
        sb["bbl"] = sb["bbl_raw"].map(valid_mn_bbl)
        sb["street_norm"] = sb["street"].map(norm_street)
        self.df("starbucks_dohmh", sb)
        closed = pd.DataFrame(self.signals["chains"]["SBUX"]["closed_manhattan_sept_2026"])
        closed["street_norm"] = closed["street"].map(norm_street)
        closed["source_url"] = self.signals["chains"]["SBUX"]["closed_list_source"]
        self.df("closed_starbucks_cited", closed)
        n_raw, n = len(raw), len(sb)
        n_bbl = int(sb["bbl"].notna().sum())
        n_new = int((sb["last_inspection_date"].astype(str) == "1900-01-01").sum())
        return {"records_in": n_raw, "records_out": n, "match_rate_pct": 100.0 * n_bbl / max(n, 1),
                "null_rate_pct": 100.0 * (n - n_bbl) / max(n, 1),
                "notes": "%d inspection rows -> %d unique camis (latest inspection kept); %d with valid Manhattan BBL; "
                         "%d not yet inspected (1900-01-01); 7 cited closures loaded" % (n_raw, n, n_bbl, n_new)}

    # ------------------------------------------------------------------ stage 2
    def ingest_nys_cvs(self):
        F = self.fields["nys"]
        name_clause = "upper(%s) like '%%CVS%%'" % F["dba"]
        if "entity" in F:
            name_clause = "(%s OR upper(%s) like '%%CVS%%')" % (name_clause, F["entity"])
        params = {"$where": "upper(%s)='NEW YORK' AND %s" % (F["county"], name_clause), "$limit": 5000,
                  "$order": F["license"]}
        rows = self.http.get_json(ENDPOINTS["nys"], params, "ingest_nys_cvs")
        recs = []
        for r in rows:
            geo = r.get(F.get("geo", ""), None) or {}
            coords = geo.get("coordinates") if isinstance(geo, dict) else None
            recs.append({"license": r.get(F["license"]), "entity": r.get(F.get("entity", ""), None),
                         "dba": r.get(F["dba"]), "street_number": (r.get(F["street_number"]) or "").strip(),
                         "street_name": (r.get(F["street_name"]) or "").strip(), "city": r.get(F.get("city", "")),
                         "zip": r.get(F.get("zip", "")), "sqft_raw": r.get(F["sqft"]),
                         "nys_lon": coords[0] if coords else None, "nys_lat": coords[1] if coords else None})
        raw = pd.DataFrame(recs)
        self.df("raw_nys_cvs", raw)
        self.con.execute(r"""
            CREATE OR REPLACE TABLE cvs_nys AS
            SELECT license, entity, dba, street_number, street_name, city, zip,
                   NULLIF(TRY_CAST(replace(sqft_raw, ',', '') AS DOUBLE), 0) AS nys_sqft,
                   TRY_CAST(nys_lat AS DOUBLE) AS nys_lat, TRY_CAST(nys_lon AS DOUBLE) AS nys_lon
            FROM raw_nys_cvs
            WHERE regexp_matches(upper(coalesce(dba, '')), '\bCVS\b') OR regexp_matches(upper(coalesce(entity, '')), '\bCVS\b')
            ORDER BY license""")
        n_raw = len(raw)
        n, n_sq = self.con.execute("SELECT COUNT(*), COUNT(nys_sqft) FROM cvs_nys").fetchall()[0]
        return {"records_in": n_raw, "records_out": n, "match_rate_pct": 100.0 * n / max(n_raw, 1),
                "null_rate_pct": 100.0 * (n - n_sq) / max(n, 1),
                "notes": "%d rows from county=New York name LIKE CVS -> %d after word-boundary CVS match; "
                         "%d missing square_footage" % (n_raw, n, n - n_sq)}

    # ------------------------------------------------------------------ stage 3
    def geosearch_bbl(self):
        todo = []
        for r in self.q("SELECT * FROM closed_starbucks_cited ORDER BY store_key").itertuples():
            todo.append(("SBUX_CLOSED", r.store_key, "%s, Manhattan, NY" % r.address))
        for r in self.q("SELECT * FROM starbucks_dohmh WHERE bbl IS NULL ORDER BY camis").itertuples():
            todo.append(("SBUX", r.camis, "%s %s, Manhattan, NY" % (txt(r.building), txt(r.street))))
        for r in self.q("SELECT * FROM cvs_nys ORDER BY license").itertuples():
            todo.append(("CVS", r.license, ("%s %s" % (r.street_number, r.street_name)).strip() + ", Manhattan, NY"))
        n_lots_est = len(self.q("SELECT 1 FROM starbucks_dohmh WHERE bbl IS NOT NULL")) + len(todo)
        reserve = math.ceil(n_lots_est / PLUTO_BATCH) + 3
        results, exceptions = [], []
        for chain, key, text in todo:
            if self.http.remaining() <= reserve:
                exceptions.append((chain, key, text, None, None, None, "http_budget_reserved_for_pluto_join"))
                continue
            try:
                g = self.http.get_json(ENDPOINTS["geosearch"], {"text": text, "size": 5}, "geosearch_bbl")
            except (HttpError, BudgetExhausted) as exc:
                exceptions.append((chain, key, text, None, None, None, "http_error: %s" % str(exc)[:120]))
                continue
            feats = g.get("features") or []
            if not feats:
                exceptions.append((chain, key, text, None, None, None, "no_features"))
                continue
            p = feats[0].get("properties", {})
            lon, lat = (feats[0].get("geometry") or {}).get("coordinates", [None, None])[:2]
            bbl_raw = ((p.get("addendum") or {}).get("pad") or {}).get("bbl")
            conf, boro = p.get("confidence"), p.get("borough")
            reason = None
            if conf is None or float(conf) < GEOSEARCH_MIN_CONFIDENCE:
                reason = "low_confidence"
            elif boro != "Manhattan":
                reason = "not_manhattan"
            elif not valid_mn_bbl(bbl_raw):
                reason = "no_valid_pad_bbl"
            if reason:
                exceptions.append((chain, key, text, conf, boro, p.get("label"), reason))
            else:
                results.append((chain, key, text, valid_mn_bbl(bbl_raw), float(conf), boro, p.get("label"), lat, lon))
        self.df("geosearch_results", pd.DataFrame(results, columns=[
            "chain", "store_id", "query_text", "bbl", "confidence", "borough", "label", "lat", "lon"]))
        self.df("geosearch_exceptions", pd.DataFrame(exceptions, columns=[
            "chain", "store_id", "query_text", "confidence", "borough", "label", "reason"]))
        self._build_store_locations()
        n_in, n_ok = len(todo), len(results)
        n_all, n_nobbl = self.con.execute("SELECT COUNT(*), COUNT(*) - COUNT(bbl) FROM store_locations").fetchall()[0]
        reasons = self.q("SELECT reason, COUNT(*) n FROM geosearch_exceptions GROUP BY 1 ORDER BY 1")
        rs = ", ".join("%s=%d" % (a, b) for a, b in zip(reasons["reason"], reasons["n"])) or "none"
        return {"records_in": n_in, "records_out": n_ok, "match_rate_pct": 100.0 * n_ok / max(n_in, 1),
                "null_rate_pct": 100.0 * n_nobbl / max(n_all, 1),
                "status": "partial" if "http_budget" in rs else "ok",
                "notes": "%d geocode requests (7 closures + Starbucks w/o valid BBL + all CVS); accepted %d at "
                         "confidence>=%.1f & borough=Manhattan; exceptions: %s" % (n_in, n_ok, GEOSEARCH_MIN_CONFIDENCE, rs)}

    def _build_store_locations(self):
        """One row per store: open Starbucks (DOHMH), closed Starbucks (cited list), open CVS (NYS)."""
        self.con.execute("""
            CREATE OR REPLACE TABLE closed_starbucks AS
            SELECT c.store_key, c.address, c.as_printed, c.zip, c.house, c.street_norm, c.source_url,
                   g.bbl, g.lat, g.lon, g.confidence AS geo_confidence, g.label AS geo_label
            FROM closed_starbucks_cited c LEFT JOIN geosearch_results g
              ON g.chain = 'SBUX_CLOSED' AND g.store_id = c.store_key ORDER BY c.store_key""")
        # Match each cited closure to DOHMH records: same BBL (house number used to break ties) or same address.
        self.con.execute("""
            CREATE OR REPLACE TABLE closure_matches AS
            WITH cand AS (
              SELECT c.store_key, s.camis, s.building, s.street, s.bbl AS dohmh_bbl, c.bbl AS closed_bbl,
                     (s.bbl IS NOT NULL AND s.bbl = c.bbl) AS bbl_hit,
                     (trim(s.building) = c.house AND s.street_norm = c.street_norm) AS addr_hit
              FROM closed_starbucks c, starbucks_dohmh s
              WHERE (s.bbl IS NOT NULL AND s.bbl = c.bbl) OR (trim(s.building) = c.house AND s.street_norm = c.street_norm)),
            per_bbl AS (SELECT store_key, COUNT(*) FILTER (WHERE bbl_hit) AS n_bbl_hits FROM cand GROUP BY 1)
            SELECT cand.*, CASE WHEN addr_hit AND bbl_hit THEN 'bbl+address' WHEN addr_hit THEN 'address'
                                WHEN n_bbl_hits = 1 THEN 'bbl (sole Starbucks on lot)'
                                ELSE 'bbl (ambiguous: several Starbucks on lot)' END AS match_method
            FROM cand JOIN per_bbl USING (store_key)
            WHERE addr_hit OR (bbl_hit AND (n_bbl_hits = 1 OR trim(building) = (SELECT house FROM closed_starbucks x WHERE x.store_key = cand.store_key)))
            ORDER BY store_key, camis""")
        self.con.execute("""
            CREATE OR REPLACE TABLE store_locations AS
            SELECT 'SBUX' AS chain, s.camis AS store_id, 'open' AS status,
                   trim(coalesce(s.building, '')) || ' ' || trim(coalesce(s.street, '')) AS store_address,
                   coalesce(s.bbl, g.bbl) AS bbl, CASE WHEN s.bbl IS NOT NULL THEN 'DOHMH bbl' WHEN g.bbl IS NOT NULL THEN 'GeoSearch PAD' END AS bbl_source,
                   coalesce(s.lat, g.lat) AS lat, coalesce(s.lon, g.lon) AS lon,
                   s.last_inspection_date, CAST(NULL AS DOUBLE) AS nys_sqft
            FROM starbucks_dohmh s
            LEFT JOIN geosearch_results g ON g.chain = 'SBUX' AND g.store_id = s.camis
            WHERE s.camis NOT IN (SELECT camis FROM closure_matches)
            UNION ALL
            SELECT 'SBUX', c.store_key, 'closed_sept_2026', c.as_printed, c.bbl,
                   CASE WHEN c.bbl IS NOT NULL THEN 'GeoSearch PAD' END,
                   coalesce(c.lat, m.lat), coalesce(c.lon, m.lon), NULL, NULL
            FROM closed_starbucks c
            LEFT JOIN (SELECT cm.store_key, any_value(s.lat) AS lat, any_value(s.lon) AS lon
                       FROM closure_matches cm JOIN starbucks_dohmh s USING (camis) GROUP BY 1) m USING (store_key)
            UNION ALL
            SELECT 'CVS', v.license, 'open', v.street_number || ' ' || v.street_name, g.bbl,
                   CASE WHEN g.bbl IS NOT NULL THEN 'GeoSearch PAD' END,
                   coalesce(g.lat, v.nys_lat), coalesce(g.lon, v.nys_lon), NULL, v.nys_sqft
            FROM cvs_nys v LEFT JOIN geosearch_results g ON g.chain = 'CVS' AND g.store_id = v.license""")

    # ------------------------------------------------------------------ stage 4
    def pluto_join(self):
        F = self.fields["pluto"]
        bbls = [r[0] for r in self.con.execute(
            "SELECT DISTINCT bbl FROM store_locations WHERE bbl IS NOT NULL ORDER BY 1").fetchall()]
        select = ",".join(F[k] for k in ALIASES["pluto"] if k in F)
        bbl_type = self.types.get("pluto", {}).get(F["bbl"])
        quoted = bbl_type != "number"
        rows, notes = [], ["bbl column type from pre-flight: %s" % (bbl_type or "unknown")]
        for i in range(0, len(bbls), PLUTO_BATCH):
            batch = bbls[i:i + PLUTO_BATCH]
            for attempt in (1, 2):
                lit = ",".join(("'%s'" % b) if quoted else b for b in batch)
                params = {"$select": select, "$where": "%s in (%s)" % (F["bbl"], lit), "$limit": 1000}
                try:
                    got = self.http.get_json(ENDPOINTS["pluto"], params, "pluto_join")
                except HttpError as exc:
                    if exc.status == 400 and attempt == 1:
                        notes.append("batch %d: HTTP 400 '%s' -> retried with %s literals" % (
                            i // PLUTO_BATCH + 1, exc.body[:80].replace("\n", " "), "numeric" if quoted else "quoted"))
                        quoted = not quoted
                        continue
                    raise
                if not got and attempt == 1:
                    notes.append("batch %d returned 0 rows -> retried with %s literals" % (
                        i // PLUTO_BATCH + 1, "numeric" if quoted else "quoted"))
                    quoted = not quoted
                    continue
                rows.extend(got)
                break
        inv = {v: k for k, v in F.items()}
        pl = pd.DataFrame(rows).rename(columns=inv) if rows else pd.DataFrame(columns=list(F))
        for k in ALIASES["pluto"]:
            if k not in pl.columns:
                pl[k] = None
        pl["bbl"] = pl["bbl"].map(valid_mn_bbl)
        self.df("raw_pluto", pl.astype("string"))
        self.con.execute("""
            CREATE OR REPLACE TABLE pluto_lots AS
            SELECT DISTINCT bbl, address AS pluto_address, zip AS pluto_zip, nullif(trim(ownername), '') AS ownername,
                   ownertype, bldgclass, TRY_CAST(numfloors AS DOUBLE) AS numfloors, TRY_CAST(unitsres AS INTEGER) AS unitsres,
                   TRY_CAST(bldgarea AS DOUBLE) AS bldgarea, TRY_CAST(comarea AS DOUBLE) AS comarea,
                   TRY_CAST(retailarea AS DOUBLE) AS retailarea, TRY_CAST(assesstot AS DOUBLE) AS assesstot
            FROM raw_pluto WHERE bbl IS NOT NULL""")
        self.con.execute("""
            CREATE OR REPLACE TABLE store_lots AS
            SELECT s.*, p.* EXCLUDE (bbl), (p.bbl IS NOT NULL) AS pluto_matched
            FROM store_locations s LEFT JOIN pluto_lots p ON p.bbl = s.bbl""")
        n_in = len(bbls)
        n_hit, n_null_owner = self.con.execute(
            "SELECT COUNT(*), COUNT(*) - COUNT(ownername) FROM pluto_lots").fetchall()[0]
        return {"records_in": n_in, "records_out": n_hit, "match_rate_pct": 100.0 * n_hit / max(n_in, 1),
                "null_rate_pct": 100.0 * n_null_owner / max(n_hit, 1),
                "notes": "%d distinct store BBLs queried in %d batch(es) of <=%d; %d PLUTO lots returned; %s" % (
                    n_in, math.ceil(n_in / PLUTO_BATCH), PLUTO_BATCH, n_hit, "; ".join(notes))}

    # ------------------------------------------------------------------ stage 5
    def filter_hygiene(self):
        kw = " OR ".join("upper(ownername) LIKE '%%%s%%'" % k.replace("'", "''") for k in INSTITUTIONAL_KEYWORDS)
        self.con.execute("""
            CREATE OR REPLACE TABLE lot_hygiene AS
            SELECT bbl, ownername, bldgclass, bldgarea, ownertype,
              CASE WHEN bldgclass LIKE 'R%%' THEN 'condo class ' || bldgclass
                   WHEN ownername IS NULL THEN 'owner name null'
                   WHEN upper(ownername) = 'UNAVAILABLE OWNER' THEN 'UNAVAILABLE OWNER'
                   WHEN upper(ownername) LIKE '%%CONDO%%' THEN 'owner name contains CONDO' END AS condo_reason,
              CASE WHEN bldgarea > %d THEN 'bldgarea > %d sf'
                   WHEN ownertype IN ('C', 'M', 'O') THEN 'PLUTO ownertype ' || ownertype || ' (public)'
                   WHEN %s THEN 'institutional/REIT keyword in owner name' END AS institutional_reason
            FROM pluto_lots""" % (MEGA_TOWER_SF, MEGA_TOWER_SF, kw))
        self.con.execute("""CREATE OR REPLACE TABLE excluded_condos AS
            SELECT l.*, h.condo_reason AS reason FROM store_lots l JOIN lot_hygiene h USING (bbl)
            WHERE h.condo_reason IS NOT NULL ORDER BY bbl, chain, store_id""")
        self.con.execute("""CREATE OR REPLACE TABLE excluded_institutional AS
            SELECT l.*, h.institutional_reason AS reason FROM store_lots l JOIN lot_hygiene h USING (bbl)
            WHERE h.condo_reason IS NULL AND h.institutional_reason IS NOT NULL ORDER BY bbl, chain, store_id""")
        self.con.execute("""CREATE OR REPLACE TABLE eligible_store_lots AS
            SELECT l.* FROM store_lots l JOIN lot_hygiene h USING (bbl)
            WHERE h.condo_reason IS NULL AND h.institutional_reason IS NULL ORDER BY bbl, chain, store_id""")
        n_in = self.con.execute("SELECT COUNT(DISTINCT bbl) FROM store_lots WHERE pluto_matched").fetchall()[0][0]
        n_c = self.con.execute("SELECT COUNT(DISTINCT bbl) FROM excluded_condos").fetchall()[0][0]
        n_i = self.con.execute("SELECT COUNT(DISTINCT bbl) FROM excluded_institutional").fetchall()[0][0]
        n_e = self.con.execute("SELECT COUNT(DISTINCT bbl) FROM eligible_store_lots").fetchall()[0][0]
        sc = self.con.execute("SELECT COUNT(*) FROM excluded_condos").fetchall()[0][0]
        si = self.con.execute("SELECT COUNT(*) FROM excluded_institutional").fetchall()[0][0]
        n_null_cls = self.con.execute("SELECT COUNT(*) - COUNT(bldgclass) FROM pluto_lots").fetchall()[0][0]
        return {"records_in": n_in, "records_out": n_e, "match_rate_pct": 100.0 * n_e / max(n_in, 1),
                "null_rate_pct": 100.0 * n_null_cls / max(n_in, 1),
                "notes": "lots: %d PLUTO-matched -> %d condo exclusions (%d stores), %d institutional/mega-tower "
                         "exclusions (%d stores), %d private lots kept" % (n_in, n_c, sc, n_i, si, n_e)}

    # ------------------------------------------------------------------ stage 6
    def _nearest(self, rows, pool):
        out = {}
        for k, la, lo in rows:
            best = None
            for k2, la2, lo2 in pool:
                if k2 == k:
                    continue
                d = haversine_mi(la, lo, la2, lo2)
                if best is None or d < best[0]:
                    best = (d, k2)
            out[k] = best
        return out

    def score_and_rank(self):
        loc = self.q("SELECT chain, store_id, status, lat, lon FROM store_locations WHERE lat IS NOT NULL AND lon IS NOT NULL")
        nn_rows = []
        for chain in ("SBUX", "CVS"):
            sub = loc[loc.chain == chain]
            key = lambda r: (r.chain, r.store_id)
            open_pts = [(key(r), r.lat, r.lon) for r in sub.itertuples() if r.status == "open"]
            all_pts = [(key(r), r.lat, r.lon) for r in sub.itertuples()]
            cur = self._nearest(open_pts, open_pts)                    # today's network (closed stores gone)
            pre = self._nearest(all_pts, all_pts)                      # pre-closure network (open + Sept 2026 closed)
            for (k, la, lo) in all_pts:
                c, p = cur.get(k), pre.get(k)
                nn_rows.append((k[0], k[1], c[0] if c else None, c[1][1] if c else None,
                                p[0] if p else None, p[1][1] if p else None))
        self.df("nearest_sibling", pd.DataFrame(nn_rows, columns=[
            "chain", "store_id", "nn_current_mi", "nn_current_id", "nn_preclosure_mi", "nn_preclosure_id"]))
        self.con.execute("""
            CREATE OR REPLACE TABLE scored_stores AS
            WITH base AS (
              SELECT e.*, n.nn_current_mi, n.nn_preclosure_mi,
                     CASE WHEN e.status = 'open' THEN n.nn_current_mi ELSE n.nn_preclosure_mi END AS nearest_sibling_mi
              FROM eligible_store_lots e LEFT JOIN nearest_sibling n USING (chain, store_id)
              WHERE e.bldgarea > 0),
            cvs_median AS (SELECT median(nys_sqft) AS m FROM cvs_nys),
            conc AS (
              SELECT b.*,
                CASE WHEN chain = 'CVS' AND nys_sqft > 0 THEN 'NYS square_footage'
                     WHEN retailarea > 0 THEN 'PLUTO retailarea'
                     WHEN comarea > 0 THEN 'PLUTO comarea (retailarea=0)'
                     WHEN chain = 'CVS' THEN 'EST: median Manhattan CVS sq ft (proxy)'
                     ELSE 'EST: %d sf Starbucks proxy' END AS exposure_basis,
                CASE WHEN chain = 'CVS' AND nys_sqft > 0 THEN nys_sqft
                     WHEN retailarea > 0 THEN retailarea
                     WHEN comarea > 0 THEN comarea
                     WHEN chain = 'CVS' THEN (SELECT m FROM cvs_median)
                     ELSE %d END AS basis_sf
              FROM base b)
            SELECT *, least(1.0, basis_sf / bldgarea) AS c_concentration,
                   least(1.0 / greatest(nearest_sibling_mi, 0.0001), %f) / %f AS k_cannibalization,
                   1.0 - least(bldgarea, %d) / %d.0 AS f_building_fit,
                   (nearest_sibling_mi < %f) AS sibling_within_quarter_mile,
                   round(100 * (%f * least(1.0, basis_sf / bldgarea)
                                + %f * least(1.0 / greatest(nearest_sibling_mi, 0.0001), %f) / %f
                                + %f * (1.0 - least(bldgarea, %d) / %d.0)), 1) AS exposure_score
            FROM conc WHERE nearest_sibling_mi IS NOT NULL""" % (
            SBUX_PROXY_SF, SBUX_PROXY_SF, CANNIBALIZATION_CAP, CANNIBALIZATION_CAP, MEGA_TOWER_SF, MEGA_TOWER_SF,
            SIBLING_RADIUS_MI, W_CONCENTRATION, W_CANNIBALIZATION, CANNIBALIZATION_CAP, CANNIBALIZATION_CAP,
            W_FIT, MEGA_TOWER_SF, MEGA_TOWER_SF))
        # Tier A: private landlords of the cited Sept 2026 closures
        self.con.execute("""
            CREATE OR REPLACE TABLE tier_a AS
            SELECT s.store_id AS closure_key, s.store_address AS closed_store_address, s.bbl, s.ownername,
                   s.pluto_address, s.bldgclass, s.numfloors, s.unitsres, s.bldgarea, s.comarea, s.retailarea,
                   s.assesstot, s.exposure_basis, s.basis_sf, round(100 * s.c_concentration, 1) AS concentration_pct,
                   round(s.nearest_sibling_mi, 3) AS nearest_sibling_mi_preclosure, s.exposure_score
            FROM scored_stores s WHERE s.status = 'closed_sept_2026' ORDER BY s.exposure_score DESC, s.bbl""")
        self.con.execute("""
            CREATE OR REPLACE TABLE tier_a_excluded AS
            SELECT c.store_key, c.as_printed, c.bbl,
                   coalesce(ec.reason, ei.reason,
                            CASE WHEN c.bbl IS NULL THEN 'no BBL (GeoSearch exception)'
                                 WHEN l.pluto_matched IS NOT TRUE THEN 'BBL not found in PLUTO'
                                 WHEN coalesce(l.bldgarea, 0) <= 0 THEN 'PLUTO bldgarea missing/0'
                                 ELSE 'no coordinates for distance' END) AS reason,
                   l.ownername, l.bldgarea, l.bldgclass
            FROM closed_starbucks c
            LEFT JOIN store_lots l ON l.chain = 'SBUX' AND l.store_id = c.store_key
            LEFT JOIN excluded_condos ec ON ec.chain = 'SBUX' AND ec.store_id = c.store_key
            LEFT JOIN excluded_institutional ei ON ei.chain = 'SBUX' AND ei.store_id = c.store_key
            WHERE c.store_key NOT IN (SELECT closure_key FROM tier_a) ORDER BY c.store_key""")
        # Tier B: open stores, one row per lot (best-scoring anchor), one lot per owner, no closed-store lots
        self.con.execute("""
            CREATE OR REPLACE TABLE tier_b_candidates AS
            WITH open_s AS (
              SELECT * FROM scored_stores WHERE status = 'open'
                AND bbl NOT IN (SELECT bbl FROM closed_starbucks WHERE bbl IS NOT NULL)),
            lot_mix AS (
              SELECT bbl, COUNT(*) AS anchors_on_lot, string_agg(DISTINCT chain, '+' ORDER BY chain) AS chains_on_lot
              FROM open_s GROUP BY bbl),
            per_lot AS (
              SELECT o.*, m.anchors_on_lot, m.chains_on_lot,
                     ROW_NUMBER() OVER (PARTITION BY o.bbl ORDER BY o.exposure_score DESC, o.chain, o.store_id) AS rn_lot
              FROM open_s o JOIN lot_mix m USING (bbl)),
            lots AS (SELECT * EXCLUDE (rn_lot) FROM per_lot WHERE rn_lot = 1),
            owners AS (
              SELECT *, regexp_replace(upper(ownername), '[^A-Z0-9]+', ' ', 'g') AS owner_key FROM lots)
            SELECT *, COUNT(*) OVER (PARTITION BY owner_key) AS owner_exposed_lots,
                   ROW_NUMBER() OVER (PARTITION BY owner_key ORDER BY exposure_score DESC, bbl) AS rn_owner
            FROM owners""")
        self.con.execute("""
            CREATE OR REPLACE TABLE tier_b_top10 AS
            SELECT ROW_NUMBER() OVER (ORDER BY exposure_score DESC, bbl) AS rank, chain, store_id, store_address,
                   bbl, ownername, pluto_address, bldgclass, numfloors, unitsres, bldgarea, comarea, retailarea, assesstot,
                   nys_sqft, exposure_basis, basis_sf, round(100 * c_concentration, 1) AS concentration_pct,
                   round(nearest_sibling_mi, 3) AS nearest_sibling_mi, sibling_within_quarter_mile,
                   round(100 * c_concentration * %f, 1) AS pts_concentration,
                   round(100 * k_cannibalization * %f, 1) AS pts_cannibalization,
                   round(100 * f_building_fit * %f, 1) AS pts_building_fit,
                   exposure_score, anchors_on_lot, chains_on_lot, owner_exposed_lots
            FROM tier_b_candidates WHERE rn_owner = 1
            ORDER BY exposure_score DESC, bbl LIMIT 10""" % (W_CONCENTRATION, W_CANNIBALIZATION, W_FIT))
        n_in = self.con.execute("SELECT COUNT(*) FROM eligible_store_lots").fetchall()[0][0]
        n_sc, n_nul = self.con.execute(
            "SELECT COUNT(*), COUNT(*) - COUNT(nearest_sibling_mi) FROM scored_stores").fetchall()[0]
        n_a = self.con.execute("SELECT COUNT(*) FROM tier_a").fetchall()[0][0]
        n_b = self.con.execute("SELECT COUNT(*) FROM tier_b_top10").fetchall()[0][0]
        n_unscored = self.con.execute("SELECT COUNT(*) FROM eligible_store_lots WHERE coalesce(bldgarea, 0) <= 0").fetchall()[0][0]
        return {"records_in": n_in, "records_out": n_sc, "match_rate_pct": 100.0 * n_sc / max(n_in, 1),
                "null_rate_pct": 100.0 * n_nul / max(n_sc, 1),
                "notes": "%d eligible store-lots -> %d scored (%d skipped: bldgarea 0/missing; rest lack coordinates); "
                         "Tier A rows=%d, Tier B rows=%d" % (n_in, n_sc, n_unscored, n_a, n_b)}

    # ------------------------------------------------------------------ stage 7
    def sanity_check(self):
        d = self.q("""SELECT s.status, n.nn_preclosure_mi AS mi FROM store_locations s
                      JOIN nearest_sibling n USING (chain, store_id)
                      WHERE s.chain = 'SBUX' AND n.nn_preclosure_mi IS NOT NULL""")
        closed = sorted(d[d.status == "closed_sept_2026"].mi.tolist())
        opened = sorted(d[d.status == "open"].mi.tolist())

        def med(x):
            return float(statistics.median(x)) if x else None

        def mean(x):
            return float(statistics.fmean(x)) if x else None
        pooled = closed + opened
        k = len(closed)
        p_value = None
        if k and opened:
            rng = random.Random(PERMUTATION_SEED)
            obs = med(closed)
            hits = sum(1 for _ in range(PERMUTATION_DRAWS) if med(rng.sample(pooled, k)) <= obs)
            p_value = (hits + 1) / (PERMUTATION_DRAWS + 1)
        row = {"network": "Manhattan Starbucks, pre-closure (open + cited Sept 2026 closures)",
               "n_closed": k, "n_open": len(opened),
               "median_closed_mi": med(closed), "median_open_mi": med(opened),
               "mean_closed_mi": mean(closed), "mean_open_mi": mean(opened),
               "pct_closed_within_quarter_mile": 100.0 * sum(x < SIBLING_RADIUS_MI for x in closed) / k if k else None,
               "pct_open_within_quarter_mile": 100.0 * sum(x < SIBLING_RADIUS_MI for x in opened) / len(opened) if opened else None,
               "permutation_p_one_sided": p_value, "permutation_draws": PERMUTATION_DRAWS, "permutation_seed": PERMUTATION_SEED}
        if k and opened:
            row["closed_closer"] = bool(row["median_closed_mi"] < row["median_open_mi"])
            row["verdict"] = ("Closed stores sat CLOSER to a sibling than open stores (median %.3f vs %.3f mi)"
                              if row["closed_closer"] else
                              "Closed stores did NOT sit closer to a sibling than open stores (median %.3f vs %.3f mi)") % (
                row["median_closed_mi"], row["median_open_mi"])
        else:
            row["closed_closer"], row["verdict"] = None, "Not computable (missing coordinates)"
        self.df("sanity_check", pd.DataFrame([row]))
        self.df("sanity_check_points", d)
        n_all = self.con.execute("SELECT COUNT(*) FROM store_locations WHERE chain = 'SBUX'").fetchall()[0][0]
        return {"records_in": n_all, "records_out": len(pooled), "match_rate_pct": 100.0 * len(pooled) / max(n_all, 1),
                "null_rate_pct": 100.0 * (n_all - len(pooled)) / max(n_all, 1),
                "notes": "%s; one-sided permutation p=%s (%d draws, seed %d)" % (
                    row["verdict"], "%.3f" % p_value if p_value is not None else "n/a", PERMUTATION_DRAWS, PERMUTATION_SEED)}

    # ------------------------------------------------------------------
    def run(self):
        started = now_utc()
        print("RUN %s  (mode=%s, HTTP cap=%d calls)" % (self.run_id, self.mode, MAX_CALLS))
        try:
            self.stage("preflight", self.preflight)
            self.stage("ingest_dohmh", self.ingest_dohmh)
            self.stage("ingest_nys_cvs", self.ingest_nys_cvs)
            self.stage("geosearch_bbl", self.geosearch_bbl)
            self.stage("pluto_join", self.pluto_join)
            self.stage("filter_hygiene", self.filter_hygiene)
            self.stage("score_and_rank", self.score_and_rank)
            self.stage("sanity_check", self.sanity_check)
            ok = True
        except Exception as exc:
            print("\nPIPELINE STOPPED: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
            ok = False
        meta = {"run_id": self.run_id, "mode": self.mode, "started_utc": started, "finished_utc": now_utc(),
                "http_calls": self.http.calls, "http_cap": MAX_CALLS, "cache_hits": self.http.cache_hits,
                "completed": ok,
                "duckdb_version": duckdb.__version__, "pandas_version": pd.__version__,
                "python_version": sys.version.split()[0]}
        self.df("run_meta", pd.DataFrame([meta]))
        self._flush_logs()
        self.con.close()
        print("HTTP calls used: %d / %d (responses read from data/raw cache: %d)" % (
            self.http.calls, MAX_CALLS, self.http.cache_hits))
        return ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["live", "replay", "mock"], required=True)
    ap.add_argument("--use-cache", action="store_true",
                    help="live mode: reuse responses already saved in data/raw instead of re-requesting them")
    ap.add_argument("--db", default=os.path.join(HERE, "radar.duckdb"))
    a = ap.parse_args()
    sys.exit(0 if Pipeline(a.mode, a.db, use_cache=a.use_cache).run() else 1)
