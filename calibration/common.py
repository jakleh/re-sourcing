"""Shared constants, normalizers and the calibration_runs stage logger."""
import json
import os
import re
import time
from datetime import date, datetime, timedelta, timezone

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "calibration.duckdb")
R = "https://data.cityofnewyork.us/resource/%s.json"
DS = {
    "master": "bnx9-e6tj", "legals": "8h5j-fqxa", "parties": "636b-3b5g", "pluto": "64uk-42ks",
    "hpd_regs": "tesw-yqqr", "hpd_contacts": "feu5-w2e2", "ecb": "6bgk-3dad", "dob": "3h2n-5cm9",
    "hpd_viol": "wvxf-dwi5", "doc_codes": "7isb-wh4c",
}

# ---- cohort design (spec section 3, frozen before any outcome was looked at) ----
SOLD_REC_LO, SOLD_REC_HI = date(2025, 1, 1), date(2026, 10, 31)
AMT_LO, AMT_HI = 3_000_000, 30_000_000
CTRL_DEED_LO, CTRL_DEED_HI = date(2024, 7, 1), date(2026, 12, 1)
ARMS_LENGTH_MIN = 1_000_000
WIN_FAR, WIN_NEAR = 545, 180            # signals must sit in [T0-545d, T0-180d]
N_SOLD_TARGET, N_CTRL_TARGET = 150, 200
SEED = 42
BASE_RATE = 0.02
MAX_BLDGAREA = 250_000
CORE_PREFIXES = ("C", "D", "K", "O", "S")
HPD_COVERAGE_MIN = 0.50                 # section-5 fallback trigger for K*/O*
MEGA_CLUSTER = 50                       # > 50 buildings = high-cardinality manager, quarantined
LIVE_OBS = date(2026, 12, 14)
LIVE_LOOKBACK = 365
FIN_TYPES = ("MTGE", "M&CON", "AGMT")   # ACRIS class "MORTGAGES & INSTRUMENTS" financing events
HOLD_LONG_YEARS = 15
REFI_LO, REFI_HI = 4, 10
DOB_HAZ_TYPES = ("IMEGNCY", "EGNCY", "UB", "COMPBLD", "FISPHAZ")


def connect(read_only=False):
    return duckdb.connect(DB_PATH, read_only=read_only)


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_runs(con):
    con.execute("""CREATE TABLE IF NOT EXISTS calibration_runs (
        run_id VARCHAR, timestamp VARCHAR, stage VARCHAR, records_in BIGINT, records_out BIGINT,
        match_rate_pct DOUBLE, null_rate_pct DOUBLE, duration_ms DOUBLE, status VARCHAR, notes VARCHAR,
        http_calls_ledger_total BIGINT)""")


class Stage:
    """with Stage(con, run_id, 'acris_sold_cohort') as st: ... st.set(records_in=..., ...)"""
    def __init__(self, con, run_id, name, client=None):
        self.con, self.run_id, self.name, self.client = con, run_id, name, client
        self.vals = dict(records_in=None, records_out=None, match_rate_pct=None, null_rate_pct=None, notes="")

    def set(self, **kw):
        self.vals.update(kw)

    def __enter__(self):
        self.t0 = time.perf_counter()
        print("[%s] stage %s ..." % (now_utc(), self.name), flush=True)
        return self

    def __exit__(self, et, ev, tb):
        ms = round((time.perf_counter() - self.t0) * 1000, 1)
        status = "ok" if et is None else "error"
        notes = self.vals["notes"] if et is None else ("%s: %s" % (et.__name__, ev))[:900]
        from http_cal import ledger_count
        v = self.vals
        self.con.execute("DELETE FROM calibration_runs WHERE run_id=? AND stage=?", [self.run_id, self.name])
        self.con.execute("INSERT INTO calibration_runs VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         [self.run_id, now_utc(), self.name, v["records_in"], v["records_out"],
                          None if v["match_rate_pct"] is None else round(float(v["match_rate_pct"]), 2),
                          None if v["null_rate_pct"] is None else round(float(v["null_rate_pct"]), 2),
                          ms, status, notes, ledger_count()])
        print("[%s] stage %s %s in %.1fs :: in=%s out=%s match=%s null=%s :: %s" % (
            now_utc(), self.name, status, ms / 1000, v["records_in"], v["records_out"], v["match_rate_pct"],
            v["null_rate_pct"], notes[:300]), flush=True)
        return False


# ---- parsing ----
def ts_to_date(s):
    if s is None or (isinstance(s, float)) or s == "":
        return None
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def ymd_to_date(s):
    s = (s or "").strip()
    if not re.fullmatch(r"\d{8}", s):
        return None
    try:
        return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except ValueError:
        return None


def bbl10(boro, block, lot):
    try:
        b, bl, lt = int(float(boro)), int(float(block)), int(float(lot))
    except (TypeError, ValueError):
        return None
    if not (1 <= b <= 5) or bl <= 0 or lt <= 0 or bl > 99999 or lt > 9999:
        return None
    return "%d%05d%04d" % (b, bl, lt)


def win_bounds(t0):
    return t0 - timedelta(days=WIN_FAR), t0 - timedelta(days=WIN_NEAR)


# ---- name / address normalization for entity resolution ----
_ws = re.compile(r"\s+")
_ENTITY_SUFFIX = re.compile(r"\b(L L C|LLC|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LP|L P|LLP|LTD|LIMITED|THE|PLLC)\b")
_STREET_WORDS = [(r"\bSTREET\b", "ST"), (r"\bAVENUE\b", "AVE"), (r"\bAV\b", "AVE"), (r"\bBOULEVARD\b", "BLVD"),
                 (r"\bPLACE\b", "PL"), (r"\bROAD\b", "RD"), (r"\bDRIVE\b", "DR"), (r"\bLANE\b", "LN"),
                 (r"\bPARKWAY\b", "PKWY"), (r"\bPLAZA\b", "PLZ"), (r"\bEAST\b", "E"), (r"\bWEST\b", "W"),
                 (r"\bNORTH\b", "N"), (r"\bSOUTH\b", "S"), (r"\bSAINT\b", "ST"), (r"\bTERRACE\b", "TER"),
                 (r"\bCOURT\b", "CT"), (r"\bHIGHWAY\b", "HWY"), (r"\bTURNPIKE\b", "TPKE"), (r"\bSUITE\b", ""),
                 (r"\bFLOOR\b", ""), (r"\bFL\b", "")]


def norm_text(s):
    if s is None or isinstance(s, float):
        return ""
    s = re.sub(r"[^A-Z0-9 ]", " ", str(s).upper())
    return _ws.sub(" ", s).strip()


def norm_entity(s):
    s = norm_text(s).replace(" AND ", " ")
    s = _ENTITY_SUFFIX.sub(" ", s)
    return _ws.sub(" ", s).strip()


def norm_street(num, street):
    n = norm_text(num)
    s = norm_text(street)
    s = re.sub(r"\b(\d+)(ST|ND|RD|TH)\b", r"\1", s)
    for pat, rep in _STREET_WORDS:
        s = re.sub(pat, rep, s)
    s = _ws.sub(" ", s).strip()
    if not n or not s:
        return ""
    return "%s %s" % (n, s)


def person_name(first, last):
    f, l = norm_text(first), norm_text(last)
    if not l:
        return ""
    return ("%s %s" % (f.split(" ")[0] if f else "", l)).strip()


def jdump(o):
    return json.dumps(o, sort_keys=True, default=str)
