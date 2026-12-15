"""ACRIS re-pull for the 13 retail-radar lots, so the one-pager's ACRIS facts can be checked offline.

RESEARCH_MEMO.md (branch claude/project-thread-3pxyav) reported an ACRIS check of the radar's 13 lots, but its raw
responses were not committed. This script pulls the same public records again from NYC Open Data and saves every
response gzip-compressed under data/raw/ with its URL, HTTP Last-Modified header and SHA-256 in data/raw/index.tsv.
verify_one_pager.py reads only these saved files.

  python3 acris_recheck.py live     # cache first, then network (polite: 0.3 s spacing, 40-request cap)
  python3 acris_recheck.py replay   # cache only, zero network; prints the facts the one-pager uses

The 13 lots are read from the radar's own outputs (tier_a_closed_landlords.csv + top_10_landlords.csv in the repo
root). Datasets: ACRIS Real Property Legals (8h5j-fqxa, BBL -> document), Master (bnx9-e6tj, document type and dates)
and Parties (636b-3b5g, names). No API key; nothing outside data.cityofnewyork.us is contacted.
"""
import csv
import gzip
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))          # repository root (this file is in calibration/one-pager/)
RAW = os.path.join(HERE, "data", "raw")
INDEX = os.path.join(RAW, "index.tsv")
BASE = "https://data.cityofnewyork.us/resource/"
LEGALS, MASTER, PARTIES = "8h5j-fqxa", "bnx9-e6tj", "636b-3b5g"
LEASE_CODES = ("MLEA", "LEAS", "TERL", "ASSTO", "SUBL")      # the memo's lease codes (ACRIS doc-control codes 7isb-wh4c)
CHAIN_NAME = re.compile(r"STARBUCKS|\bCVS\b", re.I)
BATCH = 120
CAP = 40
DELAY_S = 0.3
UA = "re-sourcing-one-pager/1.0 (public-data check; no API key)"


def radar_lots():
    lots = []
    for fn, label in (("tier_a_closed_landlords.csv", "Tier A"), ("top_10_landlords.csv", "Tier B")):
        with open(os.path.join(ROOT, fn), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                lots.append({"bbl": r["bbl"], "tier": label, "rank": r.get("rank", ""),
                             "address": r["pluto_address"], "owner": r["ownername"]})
    return lots


def url_for(ds, params):
    return BASE + ds + ".json?" + urlencode(params, quote_via=quote, safe="$(),'*:=<>")


def load_index():
    idx = {}
    if os.path.exists(INDEX):
        with open(INDEX, encoding="utf-8") as f:
            for ln in f:
                if ln.strip() and not ln.startswith("fetched_utc"):
                    ts, path, sha, lastmod, url = ln.rstrip("\n").split("\t")
                    idx[url] = {"ts": ts, "path": path, "sha": sha, "lastmod": lastmod}
    return idx


class Fetcher:
    def __init__(self, mode):
        self.mode, self.idx, self.calls = mode, load_index(), 0

    def get(self, ds, params, tag):
        url = url_for(ds, params)
        hit = self.idx.get(url)
        if hit:
            with gzip.open(os.path.join(RAW, hit["path"]), "rt", encoding="utf-8") as f:
                text = f.read()
            if hashlib.sha256(text.encode("utf-8")).hexdigest() != hit["sha"]:
                raise RuntimeError("SHA-256 mismatch for cached " + hit["path"])
            return json.loads(text)
        if self.mode != "live":
            raise RuntimeError("replay mode: not cached: " + url)
        if self.calls >= CAP:
            raise RuntimeError("request cap reached (%d)" % CAP)
        for attempt in range(4):
            time.sleep(DELAY_S * (2 ** attempt))
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=120) as resp:
                    text = resp.read().decode("utf-8")
                    lastmod = resp.headers.get("Last-Modified", "")
                break
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt == 3:
                    raise
                print("  retry after", e)
        self.calls += 1
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        path = "%s/%s.json.gz" % (tag, sha[:16])
        os.makedirs(os.path.join(RAW, tag), exist_ok=True)
        with gzip.open(os.path.join(RAW, path), "wt", encoding="utf-8") as f:
            f.write(text)
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        new = not os.path.exists(INDEX)
        with open(INDEX, "a", encoding="utf-8") as f:
            if new:
                f.write("fetched_utc\tpath\tsha256\tlast_modified\turl\n")
            f.write("\t".join([ts, path, sha, lastmod, url]) + "\n")
        self.idx[url] = {"ts": ts, "path": path, "sha": sha, "lastmod": lastmod}
        print("  fetched %-8s %6d rows  %s" % (tag, len(json.loads(text)), url[:110]))
        return json.loads(text)


def pull(mode):
    """Every request this check makes, in a fixed order, so replay sees byte-identical URLs."""
    fx = Fetcher(mode)
    lots = radar_lots()
    ors = " OR ".join("(block=%d AND lot=%d)" % (int(l["bbl"][1:6]), int(l["bbl"][6:])) for l in lots)
    legals = fx.get(LEGALS, {"$where": "borough=1 AND (%s)" % ors, "$order": "document_id,block,lot",
                             "$limit": 50000}, "legals")
    doc_ids = sorted({r["document_id"] for r in legals})
    master, parties = [], []
    for i in range(0, len(doc_ids), BATCH):
        chunk = ",".join("'%s'" % d for d in doc_ids[i:i + BATCH])
        master += fx.get(MASTER, {"$where": "document_id in(%s)" % chunk, "$order": "document_id",
                                  "$limit": 50000}, "master")
        parties += fx.get(PARTIES, {"$where": "document_id in(%s)" % chunk, "$order": "document_id,party_type,name",
                                    "$limit": 50000}, "parties")
    return lots, legals, master, parties, fx


def facts(lots, legals, master, parties):
    """The ACRIS facts the one-pager states, computed from the saved responses."""
    bbl_of = lambda r: "1%05d%04d" % (int(r["block"]), int(r["lot"]))
    lot_set = {l["bbl"] for l in lots}
    docs_by_bbl = {}
    for r in legals:
        if r.get("borough") == "1" and bbl_of(r) in lot_set:
            docs_by_bbl.setdefault(bbl_of(r), set()).add(r["document_id"])
    all_docs = set().union(*docs_by_bbl.values())
    mtype = {m["document_id"]: m for m in master}
    lease_docs = {d for d in all_docs if mtype.get(d, {}).get("doc_type") in LEASE_CODES}
    lease_by_code = {}
    for d in lease_docs:
        lease_by_code[mtype[d]["doc_type"]] = lease_by_code.get(mtype[d]["doc_type"], 0) + 1
    lots_with_lease = sorted(b for b, ds in docs_by_bbl.items() if ds & lease_docs)
    party_rows = [p for p in parties if p["document_id"] in all_docs]
    chain_docs = sorted({p["document_id"] for p in party_rows if CHAIN_NAME.search(p.get("name", ""))})
    chain_lease_docs = sorted(set(chain_docs) & lease_docs)
    chain_lots = sorted(b for b, ds in docs_by_bbl.items() if ds & set(chain_docs))
    chain_doc_types = sorted({mtype.get(d, {}).get("doc_type", "?") for d in chain_docs})

    # CKMR Corporation on the radar lots: every deed where it is a party, with both sides named
    ckmr = []
    for d in sorted({p["document_id"] for p in party_rows if "CKMR" in p.get("name", "").upper()}):
        m = mtype.get(d, {})
        side = lambda t: sorted({p["name"] for p in party_rows if p["document_id"] == d and p["party_type"] == t})
        ckmr.append({"document_id": d, "doc_type": m.get("doc_type"), "document_date": (m.get("document_date") or "")[:10],
                     "recorded": (m.get("recorded_datetime") or "")[:10], "amount": m.get("document_amt"),
                     "bbls": sorted(b for b, ds in docs_by_bbl.items() if d in ds),
                     "party1": side("1"), "party2": side("2")})
    good_through = sorted({r.get("good_through_date", "")[:10] for r in legals + master + parties} - {""})
    return {"lots": len(lot_set), "lots_with_any_doc": len(docs_by_bbl), "documents": len(all_docs),
            "master_rows_found": len(all_docs & set(mtype)), "party_rows": len(party_rows),
            "lease_docs": len(lease_docs), "lease_by_code": dict(sorted(lease_by_code.items())),
            "lots_with_lease": len(lots_with_lease), "lease_lot_bbls": lots_with_lease,
            "lots_without_lease": sorted(lot_set - set(lots_with_lease)),
            "chain_docs": len(chain_docs), "chain_doc_types": chain_doc_types, "chain_lots": len(chain_lots),
            "chain_lease_docs": len(chain_lease_docs), "ckmr_documents": ckmr, "good_through": good_through}


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "replay"
    if mode not in ("live", "replay"):
        sys.exit("usage: python3 acris_recheck.py [live|replay]")
    lots, legals, master, parties, fx = pull(mode)
    print("requests sent this run:", fx.calls)
    print(json.dumps(facts(lots, legals, master, parties), indent=2))
