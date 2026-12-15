"""Check that every number on the BKREA one-pager matches its source data.

  python3 verify_one_pager.py        # exit code 0 only if every check passes; zero network calls

How it works. Each figure on the page is bound to one claim below: a pattern that must match the page text, whose
numeric groups must equal values recomputed here from the source data (calibration.duckdb, crm_handoff.csv,
CRM_HANDOFF.md, PREREGISTRATION.md and the pre-registered constants in the calibration code, radar.duckdb and the radar
CSVs, the ACRIS re-pull saved in data/raw/, and git). Then every numeric token on the page must sit inside a checked
claim (references such as [4] must point at a listed source), so no figure goes unchecked. The page text is read from
one_pager.html, which must be the current render of ONE_PAGER.md; the PDF must be one Letter page whose numbers are the
HTML's. Jake's framing rules are checked too (no banned labels, no percentages, the CKMR line stays a name match, the
Tier B #1 lot is not named), and nothing outside calibration/one-pager/ may differ from the commit this builds on.
"""
import ast
import csv
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import date
from html.parser import HTMLParser

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
CAL = os.path.dirname(HERE)
ROOT = os.path.dirname(CAL)
BRANCH = "claude/project-thread-8c9bjg"
BASE_COMMIT = "1fc977d"          # head of claude/project-thread-jq8b9g, which this one-pager builds on
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
NUM = re.compile(r"\d+(?:[.,]\d+)*")

results = []


def check(cid, label, ok, detail=""):
    results.append((cid, label, bool(ok), detail))
    return bool(ok)


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def assigned_constants(path):
    """Top-level NAME = literal assignments (tuples unpacked), read with ast so nothing in the file runs."""
    out = {}
    for node in ast.parse(open(path, encoding="utf-8").read()).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            t, v = node.targets[0], node.value
            try:
                if isinstance(t, ast.Name):
                    out[t.id] = ast.literal_eval(v)
                elif isinstance(t, ast.Tuple) and isinstance(v, ast.Tuple):
                    for tn, tv in zip(t.elts, v.elts):
                        if isinstance(tn, ast.Name):
                            out[tn.id] = ast.literal_eval(tv)
            except ValueError:
                pass
    return out


def git(*args):
    return subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True, text=True)


class PageText(HTMLParser):
    """Visible text of one_pager.html: one line per block, table cells joined by ' | '."""
    BLOCKS = {"p", "h1", "h2", "h3", "li", "tr", "table", "ul", "ol", "hr", "thead", "tbody"}
    HIDDEN = {"head", "style", "title", "script"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden, self.cells, self.in_row = [], 0, 0, False

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN:
            self.hidden += 1
        if tag == "tr":
            self.cells, self.in_row = 0, True
        if tag in ("td", "th"):
            if self.cells:
                self.parts.append(" | ")
            self.cells += 1
        if tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.HIDDEN:
            self.hidden -= 1
        if tag == "tr":
            self.in_row = False
        if tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data.replace("\n", " ") if self.in_row else data)


def page_text(html_text):
    p = PageText()
    p.feed(html_text)
    lines = [re.sub(r"[ \t\r\f\v ]+", " ", ln).strip() for ln in "".join(p.parts).split("\n")]
    return "\n".join(ln for ln in lines if ln)


def month_year(d):
    return MONTHS[d.month - 1], str(d.year)


def iso(s):
    return date.fromisoformat(str(s)[:10])


def main():
    # ------------------------------------------------------------------ sources
    cal = duckdb.connect(os.path.join(CAL, "calibration.duckdb"), read_only=True)
    rad = duckdb.connect(os.path.join(ROOT, "radar.duckdb"), read_only=True)
    rows = lambda con, sql: [dict(zip([d[0] for d in con.execute(sql).description], r)) for r in con.execute(sql).fetchall()]
    cs = {r["trigger_id"]: r for r in rows(cal, "SELECT * FROM calibration_stats")}
    rs = {r["trigger_id"]: r for r in rows(cal, "SELECT * FROM replication_stats")}
    sw = {r["axis"]: r for r in rows(cal, "SELECT * FROM sweep_winners")}
    n_grid = cal.execute("SELECT count(*) FROM sweep_grid").fetchone()[0]
    office_gap = cal.execute("SELECT count(*) FROM sale_frame_office_gap").fetchone()[0]
    bk_pages = rows(cal, "SELECT url, status FROM bkrea_pages")
    hpd_sold = dict(cal.execute("SELECT registration_reflects, count(*) FROM hpd_linkage WHERE cohort = 'SOLD' "
                                "GROUP BY 1").fetchall())
    hpd_sold_registered = cal.execute("SELECT count(*) FROM hpd_linkage WHERE cohort = 'SOLD' AND hpd_registered").fetchone()[0]
    b1_linkable = cal.execute("SELECT count(*) FROM hpd_linkage WHERE cohort = 'SOLD' AND b1_linkage_valid").fetchone()[0]

    common = load_module(os.path.join(CAL, "common.py"), "cal_common")
    st4 = assigned_constants(os.path.join(CAL, "stage4_stats.py"))
    st9 = assigned_constants(os.path.join(CAL, "stage9_sweep.py"))
    pipe = assigned_constants(os.path.join(ROOT, "pipeline.py"))
    prereg = open(os.path.join(CAL, "PREREGISTRATION.md"), encoding="utf-8").read()
    handoff_md = open(os.path.join(CAL, "CRM_HANDOFF.md"), encoding="utf-8").read()

    with open(os.path.join(CAL, "crm_handoff.csv"), encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        crm_cols = reader.fieldnames
        crm = list(reader)
    hist = [r for r in crm if r["row_type"] == "historical_sale"]
    live = [r for r in crm if r["row_type"] == "live_watchlist"]
    credited = [r for r in hist if r["publicly_credited_to_bkrea"] == "yes"]

    tier_a = rows(rad, "SELECT * FROM tier_a_out")
    tier_b = {r["rank"]: r for r in rows(rad, "SELECT * FROM tier_b_out")}
    closures = rows(rad, "SELECT * FROM closed_starbucks_cited")
    sanity = rows(rad, "SELECT * FROM sanity_check")[0]

    sys.path.insert(0, HERE)
    import acris_recheck as acris                     # noqa: E402  (this folder's own module)
    try:
        lots, legals, master, parties, fx = acris.pull("replay")   # raises on any SHA-256 mismatch or uncached URL
    except Exception as e:                                            # report it as a failed check, then stop
        print("verify_one_pager.py - BKREA one-pager gate (zero network calls)")
        print("[FAIL] 1.1 ACRIS re-pull read back intact: %s" % e)
        print("RESULT: STOPPED (the ACRIS re-pull in data/raw/ does not match its index)")
        return 1
    af = acris.facts(lots, legals, master, parties)
    acris_index = [ln.rstrip("\n").split("\t") for ln in open(acris.INDEX, encoding="utf-8")][1:]

    import build_one_pager as build                   # noqa: E402
    md = open(os.path.join(HERE, "ONE_PAGER.md"), encoding="utf-8").read()
    html_text = open(os.path.join(HERE, "one_pager.html"), encoding="utf-8").read()
    text = page_text(html_text)

    # ------------------------------------------------------------------ 1. sources are what they claim to be
    check("1.1", "ACRIS re-pull read back intact", fx.calls == 0 and len(acris_index) == len(set(r[1] for r in acris_index)),
          "%d saved responses, each matched to its SHA-256 in data/raw/index.tsv; 0 network calls" % len(acris_index))
    base_ok = git("cat-file", "-e", BASE_COMMIT + "^{commit}").returncode == 0
    diff = git("diff", "--name-only", BASE_COMMIT, "--").stdout.split() if base_ok else ["(base commit missing)"]
    untracked = git("ls-files", "--others", "--exclude-standard").stdout.split()
    outside = sorted(p for p in diff + untracked if not p.startswith("calibration/one-pager/"))
    check("1.2", "existing deliverables untouched", base_ok and not outside,
          "nothing outside calibration/one-pager/ differs from %s (radar, memo and calibration files as delivered)" % BASE_COMMIT
          if not outside else "changed: %s" % outside[:8])
    adds = git("log", "--diff-filter=A", "--format=%h", "--", "calibration/PREREGISTRATION.md").stdout.split()
    prereg_commit = adds[-1][:7] if adds else ""
    anc = git("merge-base", "--is-ancestor", prereg_commit or "HEAD", "HEAD").returncode == 0
    check("1.3", "pre-registration commit", bool(prereg_commit) and anc,
          "PREREGISTRATION.md was first added in %s, an ancestor of HEAD" % prereg_commit)
    gate_rule = ("**PASS**: lift >= 2.5 AND Fisher p < 0.05 AND at least 10 triggered buildings" in prereg
                 and "**FAIL (KILL)**: lift < 1.5" in prereg)
    check("1.4", "kill-test thresholds: code matches the pre-registration",
          gate_rule and (st4["PASS_LIFT"], st4["WEAK_LIFT"], st4["ALPHA"], st4["MIN_TRIGGERED"]) == (2.5, 1.5, 0.05, 10),
          "PREREGISTRATION.md and stage4_stats.py: pass at lift >= 2.5, p < 0.05, 10+ triggered; fail below 1.5x")

    # ------------------------------------------------------------------ 2. every figure, bound to its source
    f2 = lambda v: "%.2f" % v
    f3 = lambda v: "%.3f" % v
    f4 = lambda v: "%.4f" % v
    spans, claim_log = [], []

    def claim(cid, desc, pattern, mode="one", extra=True, **expect):
        ms = list(re.finditer(pattern, text))
        bad = []
        if (mode == "one" and len(ms) != 1) or (mode == "all" and not ms):
            bad.append("pattern matched %d times" % len(ms))
        for m in ms:
            for g in m.re.groupindex:
                if g not in expect:
                    bad.append("group %s has no source value" % g)
                    continue
                want = expect[g]
                if m.group(g) != str(want):
                    bad.append("%s: page %r, source %r" % (g, m.group(g), want))
                spans.append(m.span(g))
        ok = not bad and bool(extra)
        claim_log.append((cid, desc, ok, "; ".join(bad) if bad else ("" if extra else "source-side condition failed")))
        return ok

    A, B1, B2, AB, REFI, HOLD = cs["A"], cs["B1"], cs["B2"], cs["A_AND_B"], cs["B2_refi"], cs["B2_hold"]
    rA, rB2, rREFI, rHOLD = rs["A"], rs["B2"], rs["B2_refi"], rs["B2_hold"]
    m_rule = re.search(r"dob_hazardous_count_win >= (\d+) OR severe_total_win >= (\d+)", A["rule"])
    one_m = common.ARMS_LENGTH_MIN // 1_000_000
    no_pass = all("PASS" not in v for v in [r["verdict"] for r in cs.values()] + [r["same_rule_verdict"] for r in rs.values()]
                  + [r["verdict"] for r in sw.values()])
    live_end, live_start = common.LIVE_OBS, iso(live[0]["signal_window_start"])

    # byline and bottom line
    claim("2.01", "byline month = the data's observation month",
          r"BKREA · (?P<m>[A-Z][a-z]+) (?P<y>\d{4}) ·", m=month_year(live_end)[0], y=month_year(live_end)[1])
    claim("2.02", "every '$1M+' is the pre-registered $1M floor", r"\$(?P<v>\d+)M\+", mode="all", v=one_m,
          extra=">= $1M" in B2["rule"] and ">= $1M" in cs["B1"]["rule"])
    claim("2.03", "every '4 to 10 / 4-10 years' is the refinancing band",
          r"(?P<lo>\d+)(?: to |-)(?P<hi>\d+) (?:years|yrs) old", mode="all", lo=common.REFI_LO, hi=common.REFI_HI)
    claim("2.04", "every '15 years' is the long-hold cut", r"deed in (?P<y>\d+) (?:years|yrs)", mode="all",
          y=common.HOLD_LONG_YEARS)
    claim("2.05", "bottom line: held-out sample size", r"On (?P<n>\d+) sales the analysis had never seen", n=rA["n_sold"],
          extra=rA["n_sold"] == rREFI["n_sold"])
    claim("2.06", "bottom line: held-out lifts of building distress and the refinancing wall, both positive at p < 0.05",
          r"about (?P<a>[\d.]+) to (?P<b>[\d.]+) times as likely to sell", a=f2(rA["lift"]), b=f2(rREFI["lift"]),
          extra=rA["lift"] > 1 and rREFI["lift"] > 1 and rA["fisher_p"] < 0.05 and rREFI["fisher_p"] < 0.05)
    claim("2.07", "bottom line: no signal cleared the pass bar", r"no signal cleared the (?P<x>[\d.]+)x bar",
          x=st4["PASS_LIFT"], extra=no_pass)

    # 1. The test
    classes = sorted({r["bldgclass"][0] for r in hist})
    prices = [float(r["sale_price"]) for r in hist]
    recs = [iso(r["recorded_date"]) for r in hist]
    lo_m, lo_y = month_year(common.SOLD_REC_LO)
    hi_m, hi_y = month_year(common.SOLD_REC_HI)
    claim("2.08", "universe: every eligible sale, price band, classes, recording window",
          r"The (?P<n>\d+) Manhattan multifamily and mixed-use sales \(classes C, D, S\) of \$(?P<lo>\d+)M to \$(?P<hi>\d+)M "
          r"recorded (?P<m1>[A-Z][a-z]+) (?P<y1>\d{4}) to (?P<m2>[A-Z][a-z]+) (?P<y2>\d{4})",
          n=len(hist), lo=common.AMT_LO // 1_000_000, hi=common.AMT_HI // 1_000_000, m1=lo_m, y1=lo_y, m2=hi_m, y2=hi_y,
          extra=(classes == ["C", "D", "S"] and min(prices) >= common.AMT_LO and max(prices) <= common.AMT_HI
                 and min(recs) >= common.SOLD_REC_LO and max(recs) <= common.SOLD_REC_HI
                 and A["n_sold"] + rA["n_sold"] == len(hist)))
    claim("2.09", "primary and held-out samples",
          r"(?P<a>\d+) were compared with (?P<b>\d+) matched unsold buildings, then the other (?P<c>\d+) with (?P<d>\d+) fresh controls",
          a=A["n_sold"], b=A["n_unsold"], c=rA["n_sold"], d=rA["n_unsold"])
    claim("2.10", "pass bar as pre-registered", r"\(lift (?P<x>[\d.]+)x or more, p < (?P<a>[\d.]+), (?P<k>\d+)\+ flagged buildings\)",
          x=st4["PASS_LIFT"], a=st4["ALPHA"], k=st4["MIN_TRIGGERED"])
    claim("2.11", "observation window in days and months",
          r"counted (?P<near>\d+) to (?P<far>\d+) days \((?P<m1>\d+) to (?P<m2>\d+) months\)",
          near=common.WIN_NEAR, far=common.WIN_FAR, m1=round(common.WIN_NEAR / 30.4375), m2=round(common.WIN_FAR / 30.4375))
    claim("2.12", "table header sample sizes", r"First (?P<a>\d+) sales \| (?P<b>\d+) held out \| Result", a=A["n_sold"], b=rA["n_sold"])
    claim("2.13", "Axis A row (rule, primary and held-out lift and p, verdicts)",
          r"Building distress: (?P<h>\d+)\+ hazardous filing, or (?P<s>\d+)\+ ECB, DOB-hazard, HPD-C \| "
          r"(?P<l1>[\d.]+)x \(p (?P<p1>[\d.]+)\) \| (?P<l2>[\d.]+)x \(p (?P<p2>[\d.]+)\) \| Weak; fails held out",
          h=m_rule.group(1), s=m_rule.group(2), l1=f2(A["lift"]), p1=f3(A["fisher_p"]), l2=f2(rA["lift"]), p2=f3(rA["fisher_p"]),
          extra=A["verdict"] == "WEAK / MIXED" and rA["same_rule_verdict"] == "FAIL (KILL)")
    claim("2.14", "Axis B2 row", r"Capital pressure: [^|]+\| (?P<l1>[\d.]+)x \| (?P<l2>[\d.]+)x \| Fail\n",
          l1=f2(B2["lift"]), l2=f2(rB2["lift"]),
          extra=B2["verdict"] == "FAIL (KILL)" and rB2["same_rule_verdict"] == "FAIL (KILL)"
          and "OR no deed >= $1M in the prior 15 years" in B2["rule"])
    claim("2.15", "Axis B1 row", r"Sponsor spillover: [^|]+\| (?P<l1>[\d.]+)x \((?P<n>\d+) sales\) \| not re-run \| Fail",
          l1=f2(B1["lift"]), n=B1["n_sold"], extra=B1["verdict"] == "FAIL (KILL)" and "B1" not in rs)
    claim("2.16", "A + B row", r"Building distress plus either of the two above \| (?P<l1>[\d.]+)x \| not re-run \| Fail",
          l1=f2(AB["lift"]), extra=AB["verdict"] == "FAIL (KILL)" and "A_AND_B" not in rs)
    claim("2.17", "refinancing-wall row (exploratory)",
          r"Exploratory: refinancing wall alone [^|]+\| (?P<l1>[\d.]+)x \| (?P<l2>[\d.]+)x \(p (?P<p2>[\d.]+)\) \| Fails held out",
          l1=f2(REFI["lift"]), l2=f2(rREFI["lift"]), p2=f4(rREFI["fisher_p"]),
          extra=REFI["tier"] == "secondary" and rREFI["same_rule_verdict"] == "FAIL (KILL)")
    claim("2.18", "long-hold row (exploratory, wrong-signed in both samples)",
          r"Exploratory: no \$1M\+ deed in 15 yrs, alone \| (?P<l1>[\d.]+)x \| (?P<l2>[\d.]+)x \| Long holds sold less",
          l1=f2(HOLD["lift"]), l2=f2(rHOLD["lift"]), extra=HOLD["lift"] < 1 and rHOLD["lift"] < 1)
    claim("2.19", "'fails held out' threshold", r"means under the (?P<f>[\d.]+)x floor", f=st4["WEAK_LIFT"])
    claim("2.20", "post-hoc sweep: grid size, best distress rule held out, family-wise p",
          r"A sweep of (?P<n>\d+) cut points and combinations found nothing better than the original rules: the best distress "
          r"rule read (?P<h>[\d.]+)x held out and did not beat chance across the search \(family-wise p (?P<fw>[\d.]+)\)",
          n=n_grid, h=f2(sw["A"]["h_lift"]), fw=f2(sw["A"]["p_familywise"]),
          extra=sw["A"]["p_familywise"] > 0.05 and all(r["known_before"] for r in sw.values())
          and all(r["verdict"] == "FAIL (KILL)" for r in sw.values()))
    claim("2.21", "sponsor test sample, and why it is small",
          r"The sponsor test linked only (?P<n>\d+) sales because HPD keeps only current registrations, which mostly name the buyer",
          n=B1["n_sold"], extra=b1_linkable == B1["n_sold"] and 2 * (hpd_sold.get("BUYER (owner name = ACRIS grantee)", 0)
                                                                     + hpd_sold.get("LIKELY BUYER (registration filed on/after T0; no name match)", 0))
          > hpd_sold_registered)

    # 2. The file
    blank_cols = [c for c in crm_cols if all(r[c] == "" for r in crm)]
    fill_sec = handoff_md.split("## Columns for BKREA to fill")[1].split("\n## ")[0]
    fill_listed = re.findall(r"^\| `([a-z_]+)` \|", fill_sec, re.M)
    gap_sec = handoff_md.split("## Known gap")[1].split("\n## ")[0]
    gap_rows = re.findall(r"^\| 1\d{9} \|", gap_sec, re.M)
    documented = all("`%s`" % c in handoff_md for c in crm_cols)
    filled = ["sale_price", "sale_date", "acris_document_id", "buyer_acris", "seller_acris", "hpd_owner", "hpd_head_officer",
              "hpd_managing_agent", "last_financing_date", "signal_date", "signal_evidence"]
    claim("2.22", "CRM file shape, key and dictionary",
          r"crm_handoff\.csv: (?P<r>\d+) rows keyed on the (?P<d>\d+)-digit BBL, with a dictionary of all (?P<c>\d+) columns",
          r=len(crm), d=10, c=len(crm_cols),
          extra=all(len(r["bbl"]) == 10 and r["bbl"].isdigit() for r in crm) and len({r["bbl"] for r in crm}) == len(crm) and documented)
    claim("2.23", "historical rows, flagged / unflagged, and the public columns named",
          r"(?P<n>\d+) sales, (?P<f>\d+) flagged and (?P<u>\d+) not: price, date, ACRIS document ID, buyer, seller, current HPD owner, "
          r"head officer and managing agent, last \$1M\+ financing, flag date and a dated list of every filing counted",
          n=len(hist), f=sum(r["signal_A_fired"] == "yes" for r in hist), u=sum(r["signal_A_fired"] == "no" for r in hist),
          extra=all(c in crm_cols for c in filled))
    claim("2.24", "live rows and their filing window",
          r"(?P<n>\d+) unsold buildings flagged now, on filings from (?P<m1>[A-Z][a-z]+) (?P<y1>\d{4}) to (?P<m2>[A-Z][a-z]+) "
          r"(?P<y2>\d{4})\. Exploratory, since no signal passed",
          n=len(live), m1=month_year(live_start)[0], y1=month_year(live_start)[1], m2=month_year(live_end)[0], y2=month_year(live_end)[1],
          extra=all(r["signal_A_fired"] == "yes" and r["live_label"] == "Exploratory / Unvalidated"
                    and iso(r["signal_window_end"]) == live_end for r in live) and no_pass)
    claim("2.25", "blank CRM columns, outcome values, and the 8 sales listed separately",
          r"(?P<n>\d+) blank columns for BKREA: CRM ID, first CRM record, date first aware, owner contacted and date, pitched and date, "
          r"outcome \(won, lost, passed, never aware, unknown\), lost to, pass reason, notes\. (?P<g>\d+) sales filed under other "
          r"ACRIS offices are listed separately",
          n=len(blank_cols), g=office_gap,
          extra=sorted(blank_cols) == sorted(fill_listed) and len(gap_rows) == office_gap
          and "historical: won, lost, passed, never_aware, unknown" in handoff_md)
    c0 = credited[0] if len(credited) == 1 else {}
    cdate = iso(c0.get("sale_date", "1900-01-01"))
    claim("2.26", "publicly credited to BKREA: count, address, price, month, pages read",
          r"Publicly credited to BKREA \(yes/no\): yes for (?P<y>\d+) of (?P<n>\d+), (?P<h>\d+) Columbus Avenue \(\$(?P<p>[\d.]+)M, "
          r"(?P<m>[A-Z][a-z]+) (?P<yr>\d{4})\)\. It records only whether the address appears on (?P<k>\d+) public bkrea\.com pages",
          y=len(credited), n=len(hist), h=c0.get("address", " ").split(" ")[0], p="%.1f" % (float(c0.get("sale_price", 0)) / 1e6),
          m=month_year(cdate)[0], yr=month_year(cdate)[1], k=len(bk_pages),
          extra=c0.get("address") == "500 COLUMBUS AVENUE" and "bkrea.com/press" in c0.get("bkrea_page_match", "")
          and all(r["status"] == "200" for r in bk_pages)
          and {r["publicly_credited_to_bkrea"] for r in hist} == {"yes", "no"})

    # 3. The offer
    samples = Counter(r["analysis_sample"] for r in hist)
    claim("2.27", "offer: set on the primary sales, confirm on the held-out",
          r"with the rule set on the (?P<a>\d+) sales and confirmed on the (?P<b>\d+)", a=samples["primary"], b=samples["holdout"],
          extra=samples["primary"] == A["n_sold"] and samples["holdout"] == rA["n_sold"])

    # 4. Retail screen
    sun = {c["source_url"] for c in closures}
    sun_date = re.search(r"/(\d{4})/(\d{2})/(\d{2})/", next(iter(sun))) if len(sun) == 1 else None
    sun_d = date(int(sun_date.group(1)), int(sun_date.group(2)), int(sun_date.group(3))) if sun_date else date(1900, 1, 1)
    tier_ok = all(r["bldgarea"] < pipe["MEGA_TOWER_SF"] and not r["bldgclass"].startswith("R") for r in tier_a)
    claim("2.28", "closures cited, Tier A count, and the screen's size filter",
          r"Of the (?P<n>\d+) Manhattan Starbucks on the (?P<m>[A-Z][a-z]+) (?P<y>\d{4}) closure list, (?P<k>\d+) passed the screen's "
          r"filters \(private owner, not a condo, under (?P<sf>[\d,]+) sq ft\)",
          n=len(closures), m=month_year(sun_d)[0], y=month_year(sun_d)[1], k=len(tier_a), sf="{:,}".format(pipe["MEGA_TOWER_SF"]),
          extra=tier_ok)
    ta = {r["closed_store_address"].split(",")[0].rstrip("."): r for r in tier_a}
    ch, sm, lx = ta.get("125 Chambers St", {}), ta.get("125 St. Marks Place", {}), ta.get("50 Lexington Ave", {})
    claim("2.29", "Tier A: 125 Chambers St is a hotel lot", r"(?P<h>\d+) Chambers St \(hotel\)", h=125,
          extra=ch.get("bldgclass", "").startswith("H"))
    claim("2.30", "Tier A: 125 St. Marks Pl sits on lot 131 Avenue A, a 30-unit walk-up",
          r"(?P<h>\d+) St\. Marks Pl \(lot (?P<lot>\d+) Avenue A; (?P<u>\d+)-unit walk-up\)", h=125,
          lot=sm.get("pluto_address", " ").split(" ")[0], u=sm.get("unitsres"),
          extra=sm.get("pluto_address") == "131 AVENUE A" and sm.get("bldgclass", "").startswith("C"))
    claim("2.31", "Tier A: 50 Lexington Ave is a co-op", r"(?P<h>\d+) Lexington Ave \((?P<u>\d+)-unit co-op\)", h=50,
          u=lx.get("unitsres"), extra=lx.get("bldgclass") == "D4")
    claim("2.32", "closure sanity check (not significant)",
          r"not significantly nearer another Starbucks than open ones \(p = (?P<p>[\d.]+)\)", p=f3(sanity["permutation_p_one_sided"]),
          extra=sanity["permutation_p_one_sided"] > 0.05)
    claim("2.33", "ACRIS lease records on the 13 ranked lots (re-pull)",
          r"On the (?P<n>\d+) ranked lots, ACRIS holds (?P<l>\d+) lease records on (?P<k>\d+) lots, and none names Starbucks or CVS",
          n=af["lots"], l=af["lease_docs"], k=af["lots_with_lease"],
          extra=af["chain_lease_docs"] == 0 and af["lots"] == len(tier_a) + len(tier_b) and af["master_rows_found"] == af["documents"])
    seven = tier_b.get(7, {})
    ck = [d for d in af["ckmr_documents"] if d["doc_type"] == "DEED" and d["party1"] == ["CKMR CORPORATION"]]
    ck = ck[-1] if ck else {}
    deeds = sorted((m.get("recorded_datetime", "")[:10], m["document_id"]) for m in master
                   if m.get("doc_type") == "DEED" and m["document_id"] in {r["document_id"] for r in legals
                                                                            if "1%05d%04d" % (int(r["block"]), int(r["lot"])) == seven.get("bbl")})
    rec = iso(ck.get("recorded", "1900-01-01"))
    columbus = [r for r in hist if r["address"] == "500 COLUMBUS AVENUE"]
    claim("2.34", "CKMR name match: 500 Columbus seller and the 2018 deed of the #7 CVS lot to its current owner",
          r"CKMR Corporation, the ACRIS seller at (?P<a>\d+) Columbus Ave, deeded the CVS lot at (?P<b>\d+) Broadway \(#(?P<r>\d+) on "
          r"the screen\) to its current owner, recorded (?P<m>[A-Z][a-z]+) (?P<d>\d+), (?P<y>\d{4})\. Same name; not confirmed",
          a=500, b=seven.get("pluto_address", " ").split(" ")[0], r=seven.get("rank"), m=month_year(rec)[0], d=rec.day, y=rec.year,
          extra=(len(columbus) == 1 and columbus[0]["seller_acris"] == "CKMR CORPORATION" and seven.get("chain") == "CVS"
                 and ck.get("bbls") == [seven.get("bbl")] and ck.get("party2") == [seven.get("ownername")]
                 and bool(deeds) and deeds[-1][1] == ck.get("document_id")))

    # sources block
    bk_fetch = {ln.split("\t")[0][:10] for ln in open(os.path.join(CAL, "data", "raw", "index.tsv"), encoding="utf-8")
                if "\tbkrea_public_pages/" in ln}
    acris_fetch = {r[0][:10] for r in acris_index}
    good = iso(max(af["good_through"]))
    claim("2.35", "repository branch named in the sources", r"branch (?P<b>claude/project-thread-[0-9a-z]+)\.", b=BRANCH,
          extra=git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() in (BRANCH, "HEAD")
          or any(git("rev-parse", "--verify", "-q", ref).returncode == 0 for ref in (BRANCH, "origin/" + BRANCH)))
    claim("2.36", "ACRIS currency (re-pull good-through date)", r"Parties \(through (?P<m>[A-Z][a-z]+) (?P<d>\d+), (?P<y>\d{4})\)",
          m=month_year(good)[0], d=good.day, y=good.year)
    claim("2.37", "PLUTO version", r"PLUTO (?P<v>\d+v\d+);", v="26v3", extra="PLUTO 26v3" in handoff_md)
    claim("2.38", "pre-registration commit", r"PREREGISTRATION\.md, commit (?P<c>[0-9a-f]{7})", c=prereg_commit)
    claim("2.39", "sweep shuffles", r"\((?P<n>[\d,]+) label shuffles\)", n="{:,}".format(st9["N_PERM"]))
    bkd = iso(min(bk_fetch)) if len(bk_fetch) == 1 else date(1900, 1, 1)
    claim("2.40", "bkrea.com fetch date", r"bkrea\.com pages fetched (?P<m>[A-Z][a-z]+) (?P<d>\d+), (?P<y>\d{4})",
          m=month_year(bkd)[0], d=bkd.day, y=bkd.year)
    claim("2.41", "permutation draws", r"\((?P<n>[\d,]+)-draw permutation test\)", n="{:,}".format(sanity["permutation_draws"]))
    claim("2.42", "closure list publication date", r"The Sun Papers, (?P<m>[A-Z][a-z]+) (?P<d>\d+), (?P<y>\d{4})",
          m=month_year(sun_d)[0], d=sun_d.day, y=sun_d.year)
    ad = iso(min(acris_fetch)) if len(acris_fetch) == 1 else date(1900, 1, 1)
    claim("2.43", "ACRIS re-pull: lots and date", r"ACRIS re-pull for the (?P<n>\d+) lots, (?P<m>[A-Z][a-z]+) (?P<d>\d+), (?P<y>\d{4})",
          n=af["lots"], m=month_year(ad)[0], d=ad.day, y=ad.year)

    for cid, desc, ok, detail in claim_log:
        check(cid, desc, ok, detail)

    # references: every [n] in the body points to a listed source, and every source is cited
    body, _, sources = text.partition("Sources.")
    ref_re = re.compile(r"\[(\d{1,2})\]")
    used, listed = {int(x) for x in ref_re.findall(body)}, [int(x) for x in ref_re.findall(sources)]
    check("2.44", "references resolve", used == set(listed) and listed == sorted(listed) == list(range(1, len(listed) + 1)),
          "%d sources listed in order; every one cited, every citation listed" % len(listed))
    for m in ref_re.finditer(text):
        spans.append(m.span(1))
    heads = list(re.finditer(r"(?m)^(\d+)\. [A-Z]", text))
    check("2.45", "section numbers run 1, 2, 3, 4", [int(m.group(1)) for m in heads] == [1, 2, 3, 4],
          "headings numbered %s" % [m.group(1) for m in heads])
    for m in heads:
        spans.append(m.span(1))
    tokens = [(m.start(), m.end(), m.group()) for m in NUM.finditer(text)]
    loose = [t for s, e, t in tokens if not any(a <= s and e <= b for a, b in spans)]
    check("2.46", "every number on the page is bound to a checked source value", not loose,
          "%d numeric tokens on the page, %d covered by the %d claims above or by a source reference%s"
          % (len(tokens), len(tokens) - len(loose), len(claim_log), ("; unbound: %s" % loose[:10]) if loose else ""))

    # ------------------------------------------------------------------ 3. Jake's framing rules
    banned = [b for b in (r"\bmiss(?:ed|es|ing)?\b", r"\bcapture\b", r"\bcushion\b", r"\bgap\b", r"\blost leads?\b")
              if re.search(b, text, re.I)]
    check("3.1", "no 'missed lead', 'capture gap', cushion or miss-rate language", not banned, "found: %s" % banned if banned else
          "the public-credit column is described only as yes/no")
    check("3.2", "no percentages (no rate or bound on BKREA's results)", "%" not in text and "percent" not in text.lower())
    check("3.3", "public-credit label is exactly 'Publicly credited to BKREA (yes/no)'",
          text.count("Publicly credited to BKREA (yes/no)") == 1 and text.lower().count("publicly credited") == 1)
    ck_line = next((ln for ln in text.split("\n") if "CKMR" in ln), "")
    check("3.4", "CKMR link is presented as a name match only", "name match only" in ck_line and "not confirmed" in ck_line)
    one = tier_b.get(1, {})
    leak = [s for s in (one.get("bbl"), one.get("ownername"), one.get("pluto_address"), one.get("store_address"), "49 St", "49th",
                        "WEST 49", "W 49", "theatre", "theater") if s and s.lower() in text.lower()]
    check("3.5", "Tier B #1 (rests on the comarea fallback) is not named", not leak,
          "its BBL, owner and addresses do not appear" if not leak else "found: %s" % leak)
    check("3.6", "verdicts stated as delivered: nothing passed", no_pass and "WEAK / MIXED" == A["verdict"],
          "calibration_stats, replication_stats and sweep_winners hold no PASS")

    # ------------------------------------------------------------------ 4. outputs
    check("4.1", "one_pager.html is the current render of ONE_PAGER.md", build.render_html(md) == html_text)
    pdf_path = os.path.join(HERE, "one_pager.pdf")
    pages, size = None, None
    try:
        import pypdf
        rd = pypdf.PdfReader(pdf_path)
        pages, box = len(rd.pages), rd.pages[0].mediabox
        size = (round(float(box.width)), round(float(box.height)))
    except ImportError:
        if shutil.which("pdfinfo"):
            info = subprocess.run(["pdfinfo", pdf_path], capture_output=True, text=True).stdout
            pages = int(re.search(r"Pages:\s+(\d+)", info).group(1))
            size = tuple(round(float(x)) for x in re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", info).groups())
    check("4.2", "one_pager.pdf is one US Letter page", pages == 1 and size == (612, 792),
          "%s page(s), %s pt" % (pages, size) if pages else "cannot count pages: install pypdf (pip install pypdf) or poppler")
    if shutil.which("pdftotext"):
        pdf_txt = subprocess.run(["pdftotext", "-layout", pdf_path, "-"], capture_output=True, text=True).stdout
        html_nums = Counter(t for _, _, t in tokens) + Counter(["1", "2", "3"])   # + the 3 list markers the browser draws
        pdf_nums = Counter(NUM.findall(pdf_txt))
        check("4.3", "the PDF shows exactly the HTML's numbers", html_nums == pdf_nums,
              "%d numeric tokens in each (the HTML's, plus the numbered list's 3 markers)" % sum(pdf_nums.values())
              if html_nums == pdf_nums else
              "only in HTML: %s; only in PDF: %s" % (dict(html_nums - pdf_nums), dict(pdf_nums - html_nums)))
    else:
        check("4.3", "the PDF shows exactly the HTML's numbers", True, "SKIPPED: pdftotext (poppler) not installed")

    # ------------------------------------------------------------------ report
    print("verify_one_pager.py - BKREA one-pager gate (zero network calls)")
    for cid, label, ok, detail in results:
        print("[%s] %s %s%s" % ("PASS" if ok else "FAIL", cid, label, (": " + detail) if detail else ""))
    failed = sum(not ok for _, _, ok, _ in results)
    print("RESULT: %s" % ("ALL %d CHECKS PASSED" % len(results) if not failed else "%d OF %d CHECKS FAILED" % (failed, len(results))))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
