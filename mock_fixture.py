"""MOCK_OFFLINE fixture: synthetic stand-ins for the four public APIs.

!!! NOTHING IN THIS FILE IS REAL REAL-ESTATE DATA !!!
Owners are named "MOCK_OFFLINE ...", every BBL sits in tax blocks 09900-09999 (Manhattan blocks
stop near 02260, so these lots cannot exist), ZIPs are 99999, store IDs start with 99.
The only real strings are the seven cited closure addresses, which come from corporate_signals.json;
their mock geocodes/BBLs/owners are synthetic too.

It exists so the full pipeline + verify.py can be built and tested while the cloud proxy blocks the
real endpoints. It deliberately includes edge cases: duplicate inspections, missing/invalid BBLs,
low-confidence and non-Manhattan geocodes, condos, mega-towers, government/university/hospital/REIT
owners, retailarea = 0, bldgarea = 0, a lot hosting both chains, a closed store sharing a lot with an
open CVS, a repeat owner, and a PLUTO bbl column typed as a number.

`python mock_fixture.py` regenerates fixtures/mock_offline/*.json (deterministic, seeded).
"""
import datetime
import json
import math
import os
import random
import re
from urllib.parse import parse_qs, urlparse

FIXTURE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "mock_offline")
TAG = "MOCK_OFFLINE"
STREETS = ["MOCK STREET", "FIXTURE AVENUE", "SYNTHETIC PLACE", "TEST BOULEVARD", "SAMPLE ROAD"]


def _bbl(block, lot):
    return "1%05d%04d" % (block, lot)


def _point(rng, t):
    """Synthetic point along a Manhattan-like axis (t in [0,1]) with lateral jitter."""
    lat = 40.704 + 0.095 * t + rng.uniform(-0.004, 0.004)
    lon = -74.012 + 0.050 * t + rng.uniform(-0.006, 0.006)
    return round(lat, 6), round(lon, 6)


def build():
    rng = random.Random(20261214)
    signals = json.load(open(os.path.join(os.path.dirname(FIXTURE_DIR), "..", "corporate_signals.json")))
    closed = signals["chains"]["SBUX"]["closed_manhattan_sept_2026"]

    pluto, geo, dohmh, nys = {}, {}, [], []

    def lot(bbl, owner, bldgclass="K1", bldgarea=None, retailarea=None, comarea=None,
            floors=None, unitsres=0, ownertype=None):
        bldgarea = bldgarea if bldgarea is not None else rng.choice([4200, 7800, 12500, 18000, 26000, 41000, 63000, 88000, 120000])
        if comarea is None:
            comarea = int(bldgarea * rng.choice([0.15, 0.3, 0.5, 1.0]))
        if retailarea is None:
            retailarea = int(comarea * rng.choice([0.0, 0.4, 0.8, 1.0]))
        pluto[bbl] = {
            "bbl": "%s.00000000" % bbl,          # emulate a number-typed column
            "address": "%d %s" % (100 + len(pluto), rng.choice(STREETS)),
            "zipcode": "99999",
            "ownername": owner, "ownertype": ownertype, "bldgclass": bldgclass,
            "numfloors": str(floors if floors is not None else rng.choice([2, 3, 5, 6, 12, 20])),
            "unitsres": str(unitsres), "bldgarea": str(bldgarea), "comarea": str(comarea),
            "retailarea": str(retailarea), "assesstot": str(int(bldgarea * rng.choice([60, 95, 140]))),
        }

    def geocode(text, bbl, lat, lon, confidence=1.0, borough="Manhattan", match_type="exact", house=None):
        """GeoSearch v2-shaped answer. house= makes GeoSearch return a different house number (a fallback)."""
        q_house, _, q_street = text.split(",")[0].strip().partition(" ")
        got_house = house if house is not None else q_house
        feats = [] if bbl is None else [{
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {"label": "%s %s, New York, NY, USA (%s)" % (got_house, q_street.upper(), TAG),
                           "name": "%s %s" % (got_house, q_street.upper()), "housenumber": got_house,
                           "street": q_street.upper(), "borough": borough, "confidence": confidence,
                           "match_type": match_type, "addendum": {"pad": {"bbl": bbl, "bin": "9" + bbl[1:7]}}},
        }]
        geo[text] = {"type": "FeatureCollection", "features": feats}

    # ---- the 7 cited closures: synthetic geocodes and lots in block 09990 ----
    closed_bbls = {}
    for i, c in enumerate(closed):
        b = _bbl(9990, i + 1)
        closed_bbls[c["store_key"]] = b
        lat, lon = _point(rng, rng.uniform(0.0, 0.45))
        if c["store_key"] == "C5":                          # fallback two doors down: no lot, point kept for distance
            geocode("%s, Manhattan, NY" % c["address"], b, lat, lon, confidence=0.8, match_type="fallback",
                    house=str(int(c["house"]) + 2))
        else:
            geocode("%s, Manhattan, NY" % c["address"], b, lat, lon,
                    **({"confidence": 0.8, "match_type": "fallback"} if c["store_key"] == "C7" else {}))
        if c["store_key"] == "C6":                          # the pre-flight probe text from the spec
            geocode("125 Chambers St Manhattan NY", b, lat, lon)
        cls, area = "K1", None
        if c["store_key"] == "C1":
            area = 1200000            # mega-tower -> excluded_institutional
        if c["store_key"] == "C3":
            cls = "R4"                # condo -> excluded_condos
        lot(b, "%s OWNER C%d LLC" % (TAG, i + 1), bldgclass=cls, bldgarea=area)

    # ---- Starbucks (DOHMH-shaped rows) ----
    sb_lots = []
    for i in range(48):
        camis = "990%05d" % (i + 1)
        b = _bbl(9900 + i // 9, i % 9 + 1)
        lat, lon = _point(rng, i / 47.0)
        building, street = str(200 + i), rng.choice(STREETS)
        bbl_field, lat_field = b, str(lat)
        if i in (5, 17, 29):
            bbl_field = ""                                  # missing -> GeoSearch, high confidence
            geocode("%s %s, Manhattan, NY" % (building, street), b, lat, lon, confidence=0.94)
        if i == 11:
            bbl_field = "0"                                 # invalid -> GeoSearch, low confidence
            geocode("%s %s, Manhattan, NY" % (building, street), b, lat, lon, confidence=0.62)
        if i == 23:
            bbl_field = "2099000001"                        # Bronx BBL -> GeoSearch says Bronx
            geocode("%s %s, Manhattan, NY" % (building, street), "2099000001", lat, lon, borough="Bronx")
        if i == 41:
            lat_field = "0"                                 # no usable coordinates
        if i == 7:                                          # matches closure C4 by BBL
            b = bbl_field = closed_bbls["C4"]
        if i == 13:                                         # matches closure C6 by address text
            building, street = "125", "CHAMBERS STREET"
        n_insp = 1 + (i % 4)
        dates = sorted(rng.sample(range(0, 900), n_insp))
        for k, d in enumerate(dates):
            date = (datetime.date(2024, 1, 2) + datetime.timedelta(days=d)).isoformat() + "T00:00:00.000"
            dohmh.append({
                "camis": camis, "dba": "STARBUCKS (%s)" % TAG, "boro": "Manhattan",
                "building": building if k == len(dates) - 1 else str(int(building) + 1000) if building.isdigit() else building,
                "street": street, "zipcode": "99999", "inspection_date": date,
                "latitude": lat_field, "longitude": str(lon), "bbl": bbl_field,
                "bin": "9" + b[1:7],
            })
        if i == 31:
            dohmh.append(dict(dohmh[-1], inspection_date="1900-01-01T00:00:00.000"))
        if i not in (11, 23) and i != 7:
            sb_lots.append(b)
            if b not in pluto and i != 37:                  # i=37: BBL with no PLUTO row
                lot(b, "%s OWNER %02d LLC" % (TAG, i + 1))
    lat, lon = _point(rng, 0.66)                                              # brand-new store, never inspected
    nb = _bbl(9906, 1)
    dohmh.append({"camis": "99000049", "dba": "STARBUCKS (%s)" % TAG, "boro": "Manhattan", "building": "249",
                  "street": "MOCK STREET", "zipcode": "99999", "inspection_date": "1900-01-01T00:00:00.000",
                  "latitude": str(lat), "longitude": str(lon), "bbl": nb, "bin": "9" + nb[1:7]})
    lot(nb, "%s OWNER 49 LLC" % TAG)
    dohmh.append(dict(dohmh[0], camis="99099998", boro="Brooklyn"))          # wrong borough
    dohmh.append(dict(dohmh[0], camis="99099999", dba="MOCK_OFFLINE DINER"))  # wrong chain

    # ---- CVS (NYS Retail Food Stores-shaped rows) ----
    for i in range(30):
        lic = "9990%04d" % (i + 1)
        b = _bbl(9960 + i // 9, i % 9 + 1)
        lat, lon = _point(rng, (i + 0.5) / 30.0)
        num, street = str(300 + i), rng.choice(STREETS)
        sqft = str(rng.choice([2800, 4500, 6200, 8900, 11000, 14500]))
        if i in (4, 19):
            sqft = ""                                       # missing square_footage
        if i == 2:                                          # shares a lot with open Starbucks #3
            b = sb_lots[3]
        if i == 9:                                          # shares a lot with closed C2 (Tier A/B overlap test)
            b = closed_bbls["C2"]
        text = "%s %s, Manhattan, NY" % (num, street)
        if i == 14:
            geocode(text, None, 0, 0)                       # GeoSearch returns nothing
        elif i == 22:
            geocode(text, b, lat, lon, confidence=0.71)     # below 0.8 -> exception
        elif i == 26:                                       # fallback to a far-away house number -> rejected
            geocode(text, b, lat, lon, confidence=0.8, match_type="fallback", house=str(int(num) + 1700))
        elif i == 27:                                       # fallback with the same house and street -> accepted
            geocode(text, b, lat, lon, confidence=0.8, match_type="fallback")
        else:
            geocode(text, b, lat, lon, confidence=rng.choice([0.86, 0.93, 1.0]))
        nys.append({
            "county": "New York", "license_number": lic, "operation_type": "Store",
            "establishment_type": "JAC", "entity_name": "%s CVS ENTITY LLC" % TAG,
            "dba_name": "CVS PHARMACY #M%03d (%s)" % (i + 1, TAG), "street_number": num,
            "street_name": street, "city": "NEW YORK", "state": "NY", "zip_code": "99999",
            "square_footage": sqft,
            "georeference": {"type": "Point", "coordinates": [lon, lat]},
        })
        if b not in pluto:
            lot(b, "%s OWNER CVS%02d LLC" % (TAG, i + 1))
    nys.append(dict(nys[0], license_number="99909999", dba_name="MCVS DELI (%s)" % TAG,
                    entity_name="%s DELI CORP" % TAG))      # passes LIKE '%CVS%', fails word match

    # ---- hygiene edge cases on specific open-store lots ----
    def edit(bbl, **kw):
        if bbl in pluto:
            pluto[bbl].update({k: (str(v) if v is not None and k not in ("ownername", "ownertype") else v) for k, v in kw.items()})
    s = sb_lots
    edit(s[0], bldgclass="R4", ownername="%s 1 CONDOMINIUM BOARD" % TAG)
    edit(s[1], ownername=None)
    edit(s[2], ownername="UNAVAILABLE OWNER")
    edit(s[4], bldgarea=410000, comarea=380000, retailarea=22000)
    edit(s[6], ownername="%s UNIVERSITY" % TAG)
    edit(s[8], ownername="%s HOSPITAL CENTER" % TAG)
    edit(s[9], ownername="%s REALTY TRUST" % TAG)
    edit(s[10], ownername="CITY OF NEW YORK (%s)" % TAG, ownertype="C")
    edit(s[12], retailarea=0, comarea=3100, bldgarea=9800)
    edit(s[14], retailarea=0, comarea=0, bldgarea=6400)
    edit(s[15], bldgarea=0)
    edit(s[16], ownername="%s OWNER 99 LLC" % TAG)
    edit(s[18], ownername="%s OWNER 99 LLC" % TAG)        # repeat owner
    return {"dohmh": dohmh, "nys": nys, "geosearch": geo, "pluto": list(pluto.values())}


def write():
    os.makedirs(FIXTURE_DIR, exist_ok=True)
    data = build()
    for name, payload in data.items():
        with open(os.path.join(FIXTURE_DIR, name + ".json"), "w") as f:
            json.dump({"_warning": "MOCK_OFFLINE synthetic fixture - not real data", "rows": payload}, f, indent=1, sort_keys=True)
    return data


def _load(name):
    with open(os.path.join(FIXTURE_DIR, name + ".json")) as f:
        return json.load(f)["rows"]


def transport(url):
    """Emulates the four endpoints closely enough to exercise the pipeline's code paths."""
    u = urlparse(url)
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    limit = int(q.get("$limit", "1000"))
    hdr = {"X-MOCK": TAG}
    if "43nn-pn8j" in u.path:
        rows = _load("dohmh")
        w = q.get("$where", "")
        if "STARBUCKS" in w.upper():
            rows = [r for r in rows if r["boro"] == "Manhattan" and "STARBUCKS" in r["dba"].upper()]
        return 200, json.dumps(rows[:limit]), hdr
    if "9a8c-vfzj" in u.path:
        rows = _load("nys")
        if "CVS" in q.get("$where", "").upper():
            rows = [r for r in rows if r["county"].upper() == "NEW YORK"
                    and ("CVS" in r["dba_name"].upper() or "CVS" in r["entity_name"].upper())]
        return 200, json.dumps(rows[:limit]), hdr
    if "geosearch" in u.netloc:
        g = _load("geosearch").get(q.get("text", ""), {"type": "FeatureCollection", "features": []})
        g = dict(g, features=g["features"][: int(q.get("size", "10"))])
        return 200, json.dumps(g), hdr
    if "64uk-42ks" in u.path:
        rows = _load("pluto")
        hdr.update({"X-SODA2-Fields": json.dumps(list(rows[0].keys())),
                    "X-SODA2-Types": json.dumps(["number" if k == "bbl" else "text" for k in rows[0].keys()])})
        w = q.get("$where", "")
        if w:
            if "'" in w:   # quoted literal against a number column
                return 400, json.dumps({"error": True, "message": "Type mismatch for #IN, is number (MOCK_OFFLINE emulation)"}), hdr
            wanted = set(re.findall(r"\d{10}", w))
            rows = [r for r in rows if r["bbl"].split(".")[0] in wanted]
        return 200, json.dumps(rows[:limit]), hdr
    return 404, "unknown mock endpoint", hdr


if __name__ == "__main__":
    d = write()
    print({k: len(v) for k, v in d.items()})
