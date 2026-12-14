"""Polite, logged HTTP client for the calibration module.

Rules (from the build spec):
  * 0.2 s between calls, exponential backoff on 429 / 5xx / network errors.
  * Hard cap of 300 HTTP requests for the WHOLE calibration build, persisted across runs in
    logs/http_ledger.tsv (every real request ever sent by this module is one ledger line).
  * Every 200 response is cached gzip-compressed under data/raw/<stage>/ and indexed in
    data/raw/index.tsv with its URL and the SHA-256 of the decoded text, so a re-run after a code
    fix is served from disk with zero HTTP calls.

Modes
  live   : cache first, then network (counts against the 300 cap).
  replay : cache only; any URL not in the cache raises (zero network).
"""
import gzip
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

HERE = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(HERE, "data", "raw")
LEDGER = os.path.join(HERE, "logs", "http_ledger.tsv")
MAX_CALLS = 300
DELAY_S = 0.2
MAX_ATTEMPTS = 4            # 1 try + 3 retries; backoff 1 s, 2 s, 4 s
TIMEOUT_S = 120
USER_AGENT = "calibration-harness/0.1 (public-data research; no API key)"
LEDGER_COLS = ["call_no", "ts_utc", "stage", "status", "attempt", "bytes", "duration_ms", "sha256", "url", "note"]


class BudgetExhausted(RuntimeError):
    pass


class HttpError(RuntimeError):
    def __init__(self, status, url, body):
        super().__init__("HTTP %s for %s :: %s" % (status, url, (body or "")[:300]))
        self.status = status
        self.url = url
        self.body = body or ""


def full_url(base, params):
    if not params:
        return base
    return base + "?" + urlencode(params, quote_via=quote, safe="$(),'*:")


def ledger_count():
    if not os.path.exists(LEDGER):
        return 0
    with open(LEDGER, encoding="utf-8") as f:
        return sum(1 for line in f if line.strip() and not line.startswith("call_no"))


class CalClient:
    def __init__(self, mode="live"):
        assert mode in ("live", "replay")
        self.mode = mode
        self.session_calls = 0
        self.cache_hits = 0
        self.cache = {}
        idx = os.path.join(RAW_DIR, "index.tsv")
        if os.path.exists(idx):
            for line in open(idx, encoding="utf-8"):
                parts = line.rstrip("\n").split("\t")
                if len(parts) == 4:
                    self.cache[parts[3]] = (os.path.join(RAW_DIR, parts[1]), parts[2])
        if not os.path.exists(LEDGER):
            os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
            with open(LEDGER, "w", encoding="utf-8") as f:
                f.write("\t".join(LEDGER_COLS) + "\n")
        if mode == "live":
            import requests
            self._requests = requests
            self.session = requests.Session()
            self.session.headers["User-Agent"] = USER_AGENT

    # ------------------------------------------------------------------ budget
    def total_calls(self):
        return ledger_count()

    def remaining(self):
        return MAX_CALLS - ledger_count()

    def _ledger(self, row):
        with open(LEDGER, "a", encoding="utf-8") as f:
            f.write("\t".join(str(row.get(c, "")) for c in LEDGER_COLS) + "\n")

    # ------------------------------------------------------------------ cache
    def _cache_path(self, stage, url, ext):
        name = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16] + ext
        return os.path.join(stage, name)

    def _save(self, stage, url, text, headers, ext):
        rel = self._cache_path(stage, url, ext + ".gz")
        path = os.path.join(RAW_DIR, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with gzip.open(path, "wt", encoding="utf-8") as f:
            f.write(text)
        keep = {k: v for k, v in headers.items()
                if k.lower().startswith(("x-soda2", "last-modified", "date", "content-type"))}
        with open(path[: -len(ext + ".gz")] + ".headers.json", "w", encoding="utf-8") as f:
            json.dump(keep, f, indent=1)
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        with open(os.path.join(RAW_DIR, "index.tsv"), "a", encoding="utf-8") as f:
            f.write("%s\t%s\t%s\t%s\n" % (datetime.now(timezone.utc).isoformat(timespec="seconds"), rel, sha, url))
        self.cache[url] = (path, sha)

    def _load(self, url):
        path, sha = self.cache[url]
        with gzip.open(path, "rt", encoding="utf-8") as f:
            text = f.read()
        if hashlib.sha256(text.encode("utf-8")).hexdigest() != sha:
            raise RuntimeError("cached response %s fails its SHA-256 check" % path)
        self.cache_hits += 1
        ext = ".json.gz" if path.endswith(".json.gz") else ".html.gz"
        hdr = path[: -len(ext)] + ".headers.json"
        headers = json.load(open(hdr)) if os.path.exists(hdr) else {}
        return text, headers

    # ------------------------------------------------------------------ fetch
    def _fetch(self, url, stage, ext):
        if url in self.cache:
            return self._load(url)
        if self.mode == "replay":
            raise HttpError(0, url, "replay mode: URL not in data/raw/index.tsv")
        attempt = 0
        while True:
            n = ledger_count()
            if n >= MAX_CALLS:
                raise BudgetExhausted("HTTP cap of %d requests reached before %s" % (MAX_CALLS, url))
            time.sleep(DELAY_S)
            attempt += 1
            t0 = time.perf_counter()
            try:
                r = self.session.get(url, timeout=TIMEOUT_S)
                status, text, headers = r.status_code, r.text, dict(r.headers)
            except self._requests.RequestException as exc:
                status, text, headers = 0, "%s: %s" % (type(exc).__name__, exc), {}
            ms = round((time.perf_counter() - t0) * 1000, 1)
            self.session_calls += 1
            self._ledger({"call_no": n + 1, "ts_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "stage": stage, "status": status, "attempt": attempt, "bytes": len(text or ""),
                          "duration_ms": ms,
                          "sha256": hashlib.sha256((text or "").encode("utf-8")).hexdigest() if status == 200 else "",
                          "url": url, "note": "" if status == 200 else (text or "")[:200].replace("\t", " ").replace("\n", " ")})
            if status == 200:
                self._save(stage, url, text, headers, ext)
                return text, headers
            if (status == 0 or status == 429 or status >= 500) and attempt < MAX_ATTEMPTS:
                time.sleep(2 ** (attempt - 1))
                continue
            raise HttpError(status, url, text)

    def get_json(self, base, params, stage, with_headers=False):
        text, headers = self._fetch(full_url(base, params), stage, ".json")
        data = json.loads(text)
        return (data, headers) if with_headers else data

    def get_text(self, url, stage, with_headers=False):
        text, headers = self._fetch(url, stage, ".html")
        return (text, headers) if with_headers else text

    def soql_all(self, base, params, stage, page=50000, max_pages=12):
        """Pages a SoQL query with $limit/$offset (params must carry a stable $order)."""
        assert "$order" in params, "paging needs a stable $order"
        out = []
        for i in range(max_pages):
            p = dict(params)
            p["$limit"] = page
            p["$offset"] = i * page
            rows = self.get_json(base, p, stage)
            out.extend(rows)
            if len(rows) < page:
                return out
        raise RuntimeError("soql_all hit max_pages=%d for %s" % (max_pages, base))
