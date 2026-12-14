"""Polite, logged HTTP client with a hard call budget.

Modes
  live   : real HTTPS with `requests` (0.2 s between calls, exponential backoff on 429/5xx,
           150-call hard cap). Every 200 response is saved under data/raw/ with its URL and SHA-256.
           With use_cache=True, a URL already saved in data/raw/index.tsv is read from disk instead
           of being re-requested (polite re-runs after a code fix).
  replay : no network at all; every URL must already be in data/raw/index.tsv (byte-identical
           rebuild of radar.duckdb from a saved live pull).
  mock   : MOCK_OFFLINE fixture transport (mock_fixture.py). Same interface and same budget
           accounting, so the cap/backoff/logging code paths are exercised offline.
"""
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

MAX_CALLS = 150
DELAY_S = 0.2
MAX_ATTEMPTS = 4          # 1 try + 3 retries, backoff 1 s, 2 s, 4 s
USER_AGENT = "retail-anchor-radar-prototype/0.1 (public-data research)"


class BudgetExhausted(RuntimeError):
    pass


class HttpError(RuntimeError):
    def __init__(self, status, url, body):
        super().__init__("HTTP %s for %s :: %s" % (status, url, (body or "")[:300]))
        self.status = status
        self.url = url
        self.body = body or ""


def full_url(base, params):
    return base + ("?" + urlencode(params, safe="$(),'*:") if params else "")


class HttpClient:
    def __init__(self, mode, raw_dir="data/raw", transport=None, use_cache=False):
        self.mode = mode
        self.calls = 0
        self.cache_hits = 0
        self.log = []
        self.raw_dir = raw_dir
        self.transport = transport
        self.cache = {}
        if mode == "replay" or use_cache:
            idx = os.path.join(raw_dir, "index.tsv")
            if os.path.exists(idx):
                for line in open(idx, encoding="utf-8"):
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) == 4:
                        self.cache[parts[3]] = (os.path.join(raw_dir, parts[1]), parts[2])
            if mode == "replay" and not self.cache:
                raise RuntimeError("replay mode needs %s (run --mode live first)" % idx)
        if mode == "live":
            import requests
            self._requests = requests
            self.session = requests.Session()
            self.session.headers["User-Agent"] = USER_AGENT

    def remaining(self):
        return MAX_CALLS - self.calls

    def _send(self, url):
        """Returns (status, text, headers). status 0 means a network-level error."""
        if self.mode == "mock":
            return self.transport(url)
        try:
            r = self.session.get(url, timeout=30)
            return r.status_code, r.text, dict(r.headers)
        except self._requests.RequestException as exc:  # DNS, TLS, proxy, timeout
            return 0, "%s: %s" % (type(exc).__name__, exc), {}

    def _from_cache(self, url, stage):
        path, sha = self.cache[url]
        text = open(path, encoding="utf-8").read()
        if hashlib.sha256(text.encode("utf-8")).hexdigest() != sha:
            raise RuntimeError("cached response %s fails its SHA-256 check" % path)
        self.cache_hits += 1
        self.log.append({"call_no": None, "ts_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "stage": stage, "url": url, "status": 200, "attempt": 0, "bytes": len(text),
                         "duration_ms": 0.0, "sha256": sha, "error": "served from data/raw cache (no HTTP call)"})
        hdr_path = path[:-5] + ".headers.json"
        headers = json.load(open(hdr_path)) if os.path.exists(hdr_path) else {}
        return json.loads(text), headers

    def get_json(self, base, params, stage, with_headers=False):
        url = full_url(base, params)
        if url in self.cache:
            data, headers = self._from_cache(url, stage)
            return (data, headers) if with_headers else data
        if self.mode == "replay":
            raise HttpError(0, url, "replay mode: URL not found in data/raw/index.tsv")
        attempt = 0
        while True:
            if self.calls >= MAX_CALLS:
                raise BudgetExhausted("HTTP budget of %d calls exhausted before %s" % (MAX_CALLS, url))
            if self.mode == "live":
                time.sleep(DELAY_S)
            attempt += 1
            self.calls += 1
            t0 = time.perf_counter()
            status, text, headers = self._send(url)
            ms = round((time.perf_counter() - t0) * 1000, 1)
            self.log.append({
                "call_no": self.calls, "ts_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "stage": stage, "url": url, "status": status, "attempt": attempt,
                "bytes": len(text or ""), "duration_ms": ms,
                "sha256": hashlib.sha256((text or "").encode("utf-8")).hexdigest() if status == 200 else None,
                "error": None if status == 200 else (text or "")[:300],
            })
            if status == 200:
                if self.mode == "live":
                    self._save_raw(stage, url, text, headers)
                data = json.loads(text)
                return (data, headers) if with_headers else data
            retryable = status == 0 or status == 429 or status >= 500
            if retryable and attempt < MAX_ATTEMPTS:
                if self.mode == "live":
                    time.sleep(2 ** (attempt - 1))
                continue
            raise HttpError(status, url, text)

    def _save_raw(self, stage, url, text, headers):
        d = os.path.join(self.raw_dir, stage)
        os.makedirs(d, exist_ok=True)
        name = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16] + ".json"
        with open(os.path.join(d, name), "w", encoding="utf-8") as f:
            f.write(text)
        keep = {k: v for k, v in headers.items() if k.lower().startswith(("x-soda2", "last-modified", "date"))}
        with open(os.path.join(d, name[:-5] + ".headers.json"), "w", encoding="utf-8") as f:
            json.dump(keep, f, indent=1)
        with open(os.path.join(self.raw_dir, "index.tsv"), "a", encoding="utf-8") as f:
            f.write("%s\t%s/%s\t%s\t%s\n" % (
                datetime.now(timezone.utc).isoformat(timespec="seconds"), stage, name,
                hashlib.sha256(text.encode("utf-8")).hexdigest(), url))
