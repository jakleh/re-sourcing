"""Deliverables: CALIBRATION_BRIEF.md, calibration_report.html, historical_calibration_results.csv,
live_watchlist.csv, calibration_stats.csv, sweep_grid.csv. Every number is read from calibration.duckdb.

    python3 outputs_cal.py                      # write deliverables (verify section left as a placeholder)
    python3 outputs_cal.py --paste-verify FILE  # paste verify_calibration.py's output into the brief
"""
import html
import json
import os
import re
import sys

import duckdb
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
BRIEF = os.path.join(HERE, "CALIBRATION_BRIEF.md")
VERIFY_START = "<!-- VERIFY_OUTPUT_START -->"
VERIFY_END = "<!-- VERIFY_OUTPUT_END -->"
FILL_COLS = ["crm_property_id", "crm_first_record_date", "date_first_aware", "owner_contacted", "first_owner_contact_date",
             "pitched", "pitch_date", "outcome", "lost_to", "pass_reason", "crm_notes"]


# ---------------------------------------------------------------- formatting (mirrored in verify_calibration.py)
def pct(x):
    return "%.1f%%" % (100 * x)


def x2(x):
    return "%.2f" % x


def p4(p):
    return "<0.0001" if p < 0.0001 else "%.4f" % p


def prob(x):
    return "%.2f%%" % (100 * x)


def money(x):
    return "${:,.0f}".format(x)


def esc(s):
    return "" if s is None or (isinstance(s, float) and pd.isna(s)) else str(s).replace("|", "/")


def q(con, sql):
    return con.execute(sql).df()


def results_row(r):
    pop = "all" if r["population"] == "P_all" else "linked"
    return ("| %s | %s %d / %d | %s (%d/%d) | %s (%d/%d) | %sx [%s, %s] | %s [%s, %s] | %s | %s | %s | **%s** |" % (
        r["trigger"], pop, r["n_sold"], r["n_unsold"], pct(r["sold_rate"]), r["a_sold_trig"], r["n_sold"],
        pct(r["unsold_rate"]), r["c_unsold_trig"], r["n_unsold"], x2(r["lift"]), x2(r["lift_ci_lo"]), x2(r["lift_ci_hi"]),
        x2(r["odds_ratio"]), x2(r["or_ci_lo"]), x2(r["or_ci_hi"]), p4(r["fisher_p"]),
        p4(r["holm_p"]) if r["tier"] == "primary" else "n/a", prob(r["p_sale_given_trigger"]),
        r["verdict"]))


def repl_row(r):
    return "| %s | %s (%d/%d) | %s (%d/%d) | %sx [%s, %s] | %s | %s | %sx | %s |" % (
        r["trigger"], pct(r["sold_rate"]), r["a_sold_trig"], r["n_sold"], pct(r["unsold_rate"]), r["c_unsold_trig"],
        r["n_unsold"], x2(r["lift"]), x2(r["lift_ci_lo"]), x2(r["lift_ci_hi"]), p4(r["fisher_p"]), r["same_rule_verdict"],
        x2(r["in_sample_lift"]), "yes" if r["direction_replicates"] else "no")


def build(con):
    d = {}
    d["stats"] = q(con, "SELECT * FROM calibration_stats")
    d["repl"] = q(con, "SELECT * FROM replication_stats")
    d["runs"] = q(con, "SELECT * FROM calibration_runs ORDER BY timestamp")
    d["funnel"] = q(con, "SELECT * FROM sold_hygiene_funnel ORDER BY step")
    d["cov"] = q(con, "SELECT * FROM hpd_coverage_by_prefix_sold_pool")
    d["link"] = q(con, "SELECT cohort, registration_reflects, count(*) n FROM hpd_linkage GROUP BY ALL ORDER BY 1, 3 DESC")
    d["mega"] = q(con, "SELECT * FROM high_cardinality_managers ORDER BY n_buildings_key DESC")
    d["clusters"] = q(con, "SELECT * FROM sponsor_clusters")
    d["spot"] = q(con, "SELECT * FROM capture_spotcheck ORDER BY rank")
    d["live"] = q(con, "SELECT * FROM live_watchlist ORDER BY rank")
    d["pages"] = q(con, "SELECT * FROM bkrea_pages")
    d["features"] = q(con, "SELECT f.*, c.address, c.zipcode, c.bldgclass, c.bldgarea, c.unitsres, c.yearbuilt, c.document_id, "
                           "c.deed_amt, c.rec_date, c.t0_source, c.match_level FROM features f JOIN cohort c USING (bbl) ORDER BY f.cohort, f.bbl")
    d["cohort_n"] = q(con, "SELECT cohort, count(*) n FROM cohort GROUP BY 1")
    d["sibs"] = q(con, "SELECT l.cohort, count(*) n, sum((f.n_siblings>0)::int) with_sib, avg(f.n_siblings) avg_sib, "
                       "sum(CASE WHEN f.n_siblings>0 THEN f.signal_B1::int END) b1_with_sib FROM features f JOIN hpd_linkage l USING (bbl) "
                       "WHERE f.b1_linkage_valid GROUP BY 1")
    d["params"] = dict(con.execute("SELECT k, v FROM design_params").fetchall())
    d["params_ctrl"] = dict(con.execute("SELECT k, v FROM design_params_ctrl").fetchall())
    d["pull"] = dict(con.execute("SELECT k, v FROM pull_params").fetchall())
    d["ownertype"] = q(con, "SELECT cohort, coalesce(ownertype, '') ot, count(*) n FROM cohort GROUP BY ALL")
    d["schema"] = json.load(open(os.path.join(HERE, "logs", "step0_schema.json")))
    d["crm"] = q(con, "SELECT * FROM crm_handoff")
    d["keys"] = con.execute("SELECT count(*), count(DISTINCT sponsor_key), count(DISTINCT bbl) FROM sponsor_keys_cohort").fetchone()
    d["shared_deeds"] = con.execute(
        "SELECT count(DISTINCT h.bbl), count(DISTINCT c.bbl), count(DISTINCT h.document_id) FROM holdout_cohort h "
        "JOIN cohort c ON h.document_id = c.document_id WHERE h.cohort = 'SOLD_HOLDOUT' AND c.cohort = 'SOLD'").fetchone()
    # coverage correction for held-out windows that start before the main violation pulls
    d["covfix"] = q(con, "SELECT * FROM replication_coverage_fix")
    pull = d["pull"]
    lo_s, hi_s, ulo = pull.get("slice_lo"), pull.get("slice_hi"), pull["union_lo"]
    d["slice"] = {"union_lo": ulo, "slice_lo": lo_s, "slice_hi": hi_s}
    if lo_s:
        d["slice"].update({
            "n_ecb": con.execute("SELECT count(*) FROM viol_ecb_mn WHERE signal_date BETWEEN ? AND ?", [lo_s, hi_s]).fetchone()[0],
            "n_dob": con.execute("SELECT count(*) FROM viol_dob_haz_mn WHERE signal_date BETWEEN ? AND ?", [lo_s, hi_s]).fetchone()[0],
            "n_hpd": con.execute("SELECT coalesce(sum(n), 0) FROM viol_hpd_c_mn WHERE signal_date BETWEEN ? AND ?", [lo_s, hi_s]).fetchone()[0]})
    d["slice"]["early"] = con.execute(
        "SELECT count(*), sum((cohort='SOLD_HOLDOUT')::int), sum((cohort='UNSOLD_HOLDOUT')::int), max(DATE '%s' - win_lo) "
        "FROM holdout_cohort WHERE win_lo < DATE '%s'" % (ulo, ulo)).fetchone()
    d["slice"]["in_window"] = con.execute(
        "SELECT count(*) FROM feature_events WHERE axis='A' AND signal_date < DATE '%s'" % ulo).fetchone()[0]
    # post-hoc follow-up (PREREGISTRATION.md Addendum A)
    d["fu_stats"] = q(con, "SELECT * FROM followup_stats")
    d["fu_link"] = q(con, "SELECT cohort, count(*) n, sum(hpd_registered::int) registered, sum(b1_linkage_valid::int) valid "
                          "FROM followup_linkage GROUP BY 1").set_index("cohort")
    d["fu_feat"] = q(con, "SELECT * FROM followup_features")
    d["fu_deeds"] = q(con, "SELECT * FROM followup_sibling_deeds")
    d["fu_clusters"] = con.execute("SELECT count(*), sum(is_mega::int) FROM followup_sponsor_clusters").fetchone()
    d["fu_keys"] = con.execute("SELECT count(DISTINCT sponsor_key) FROM followup_sponsor_keys").fetchone()[0]
    d["fu_sibs"] = con.execute("SELECT count(DISTINCT l.sib_bbl), count(DISTINCT CASE WHEN substr(l.sib_bbl, 1, 1) <> '1' THEN l.sib_bbl END) "
                               "FROM followup_sibling_links l JOIN followup_features f USING (bbl)").fetchone()
    d["fu_pairkeys"] = q(con, "SELECT p.bbl, p.sib_bbl, string_agg(DISTINCT l.key_type, '+' ORDER BY l.key_type) kt "
                              "FROM (SELECT DISTINCT bbl, sib_bbl FROM followup_sibling_deeds) p "
                              "JOIN followup_sibling_links l USING (bbl, sib_bbl) GROUP BY 1, 2")
    # recording-office correction (Stage 1b + Stage 8)
    d["ofix"] = q(con, "SELECT * FROM recording_office_fix")
    d["oflags"] = q(con, "SELECT * FROM recording_office_flag_changes").set_index(["sample", "flag"])
    d["oaudit"] = dict(con.execute("SELECT k, n FROM recording_office_audit").fetchall())
    d["ogap"] = q(con, "SELECT * FROM sale_frame_office_gap ORDER BY t0, bbl")
    d["olive"] = q(con, "SELECT * FROM live_scan_office_removed ORDER BY bbl")
    d["olive_n"] = con.execute("SELECT count(*) FROM live_scan_triggered").fetchone()[0]
    d["olive_top_min"] = con.execute("SELECT min(severity) FROM live_watchlist_top30").fetchone()[0]
    d["olive_top"] = q(con, "SELECT t.rank, t.bbl, t.address, t.last_financing_event, t.exploratory_refi_wall_4_10y, "
                            "o.last_financing_event AS lfe0, o.exploratory_refi_wall_4_10y AS rw0 FROM live_watchlist_top30 t "
                            "JOIN live_top30_office1 o USING (bbl) ORDER BY t.rank")
    d["olots"] = con.execute(
        "SELECT count(DISTINCT l.bbl) FROM (SELECT document_id, bbl FROM cohort_legals_full UNION SELECT document_id, bbl "
        "FROM holdout_legals_full) l JOIN acris_master_other_offices USING (document_id) "
        "WHERE l.bbl IN (SELECT bbl FROM cohort UNION SELECT bbl FROM holdout_cohort)").fetchone()[0]
    d["n_ctrl_all"] = con.execute("SELECT (SELECT count(*) FROM cohort WHERE cohort='UNSOLD') + "
                                  "(SELECT count(*) FROM holdout_cohort WHERE cohort='UNSOLD_HOLDOUT')").fetchone()[0]
    d["n_cohort_all"] = con.execute("SELECT (SELECT count(*) FROM cohort) + (SELECT count(*) FROM holdout_cohort)").fetchone()[0]
    d["ctrl_fail"] = con.execute(
        "SELECT count(DISTINCT bbl) FROM (SELECT bbl FROM control_verification_failures UNION ALL "
        "SELECT bbl FROM control_verification_failures_offices)").fetchone()[0]
    # post-hoc sweep (PREREGISTRATION.md Addendum B)
    d["sweep"] = q(con, "SELECT * FROM sweep_grid ORDER BY grid_order")
    d["sweep_w"] = q(con, "SELECT * FROM sweep_winners ORDER BY axis")
    d["dobhaz"] = con.execute("SELECT count(*), min(signal_date), max(signal_date) FROM viol_dob_haz_mn").fetchone()
    d["d_primary"] = con.execute("SELECT count(*) FROM features WHERE dob_haz_viol_win > 0").fetchone()[0]
    import subprocess
    d["sweep_commit"] = (subprocess.run(["git", "log", "--reverse", "--format=%h", "-S## Addendum B", "--",
                                         "PREREGISTRATION.md"], cwd=HERE, capture_output=True, text=True).stdout.split()
                         or ["(uncommitted)"])[0]
    from http_cal import ledger_count
    d["ledger"] = ledger_count()
    return d


def plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def fu_row(r):
    """One row of the post-hoc follow-up table (mirrored in verify_calibration.py)."""
    a, b, c, dd = int(r["a_sold_trig"]), int(r["b_sold_not"]), int(r["c_unsold_trig"]), int(r["d_unsold_not"])
    head = "| %s | %s (%d/%d) | %s (%d/%d) |" % (r["trigger"], pct(a / (a + b)), a, a + b, pct(c / (c + dd)), c, c + dd)
    if str(r["verdict"]).startswith("COUNTS ONLY"):
        return head + " n/a | n/a | n/a | **%s** |" % r["verdict"]
    return head + " %sx [%s, %s] | %s [%s, %s] | %s | **%s** |" % (
        x2(r["lift"]), x2(r["lift_ci_lo"]), x2(r["lift_ci_hi"]), x2(r["odds_ratio"]), x2(r["or_ci_lo"]), x2(r["or_ci_hi"]),
        p4(r["fisher_p"]), r["verdict"])


def fu_facts(d):
    """Counts the follow-up text quotes, all read from the database."""
    fs = d["fu_stats"].set_index("trigger_id")
    lk, fe, dj = d["fu_link"], d["fu_feat"], d["fu_deeds"]
    by_deed = dj.drop_duplicates("document_id")
    pk = d["fu_pairkeys"]
    return {
        "H": fs.loc["H_S"], "HS": fs.loc["H_S_sponsor_sold"],
        "n_sold": int(lk.loc["SOLD_HOLDOUT", "n"]), "n_ctrl": int(lk.loc["UNSOLD_HOLDOUT", "n"]),
        "reg_sold": int(lk.loc["SOLD_HOLDOUT", "registered"]), "val_sold": int(lk.loc["SOLD_HOLDOUT", "valid"]),
        "reg_ctrl": int(lk.loc["UNSOLD_HOLDOUT", "registered"]), "val_ctrl": int(lk.loc["UNSOLD_HOLDOUT", "valid"]),
        "sib_sold": int(((fe.cohort == "SOLD_HOLDOUT") & (fe.n_siblings > 0)).sum()),
        "sib_ctrl": int(((fe.cohort == "UNSOLD_HOLDOUT") & (fe.n_siblings > 0)).sum()),
        "keys": int(d["fu_keys"]), "clusters": int(d["fu_clusters"][0]), "mega": int(d["fu_clusters"][1]),
        "sib_lots": int(d["fu_sibs"][0]), "sib_outer": int(d["fu_sibs"][1]),
        "n_rows": len(dj), "n_deeds": int(dj.document_id.nunique()),
        "n_outer_deeds": int((by_deed.sib_bbl.str[0] != "1").sum()),
        "bought": int((by_deed.side == "sponsor bought").sum()), "sold": int((by_deed.side == "sponsor sold").sum()),
        "unclear": int((by_deed.side == "unclear").sum()),
        "pairs": len(pk), "pairs_agent_only": int((pk.kt == "Agent").sum()),
    }


OFIX_SAMPLE = {"primary": "Primary", "held_out": "Held-out", "follow_up": "Follow-up (held-out, linked)"}


def ofix_side(r, tag):
    base = "%d/%d vs %d/%d" % (int(r["a_" + tag]), int(r["n_sold"]), int(r["c_" + tag]), int(r["n_unsold"]))
    if r["lift_" + tag] is None or pd.isna(r["lift_" + tag]):
        return base
    return "%s, %sx [%s, %s], p %s" % (base, x2(r["lift_" + tag]), x2(r["lift_ci_lo_" + tag]), x2(r["lift_ci_hi_" + tag]),
                                       p4(r["fisher_p_" + tag]))


def ofix_verdict(v):
    v = str(v)
    return "exploratory" if v.startswith("exploratory") else ("counts only" if v.startswith("COUNTS ONLY") else v)


def ofix_row(r):
    """One row of the recording-office correction table (mirrored in verify_calibration.py)."""
    vb, va = ofix_verdict(r["verdict_before"]), ofix_verdict(r["verdict_after"])
    return "| %s | %s | %s | %s | %s |" % (
        OFIX_SAMPLE[r["sample"]], r["trigger"], ofix_side(r, "before"), ofix_side(r, "after") if r["changed"] else "unchanged",
        ("%s (unchanged)" % va) if vb == va else "**%s -> %s**" % (vb, va))


def office_facts(d):
    """Counts the correction text quotes, all read from the database."""
    fx, fl, au = d["ofix"], d["oflags"], d["oaudit"]
    fd = d["fu_deeds"]
    new = fd[~fd.first_report.astype(bool)].drop_duplicates("document_id")
    vch = fx[fx.verdict_changed.astype(bool)]
    top = d["olive_top"]

    def f(sample, flag, k):
        return int(fl.loc[(sample, flag), k])
    return {
        "n_docs": int(au["other_office_documents"]), "mn_deeds": int(au["mn_deeds_1m_docid_2023_2026"]),
        "mn_other": int(au["mn_deeds_1m_docid_2023_2026_other_office"]), "gap": int(au["frame_gap_lots"]),
        "pool": int(au["scope_pool_lots"]), "t0_moved": int(au["eligible_sales_t0_moved"]),
        "ctrl_fail": int(d["ctrl_fail"]), "n_ctrl": int(d["n_ctrl_all"]), "olots": int(d["olots"]), "n_cohort": int(d["n_cohort_all"]),
        "vch": vch, "n_changed": int(fx.changed.astype(bool).sum()), "fu": fx[(fx["sample"] == "follow_up") & (fx.trigger_id == "H_S")].iloc[0],
        "b1_deed": fx[(fx["sample"] == "primary") & (fx.trigger_id == "B1_deed")].iloc[0],
        "hold_off": (f("primary", "long_hold", "on_to_off_sold"), f("primary", "long_hold", "on_to_off_ctrl"),
                     f("held_out", "long_hold", "on_to_off_sold"), f("held_out", "long_hold", "on_to_off_ctrl")),
        "refi_on": (f("primary", "refi_wall", "off_to_on_sold") + f("primary", "refi_wall", "off_to_on_ctrl"),
                    f("primary", "refi_wall", "on_to_off_sold") + f("primary", "refi_wall", "on_to_off_ctrl"),
                    f("held_out", "refi_wall", "off_to_on_sold") + f("held_out", "refi_wall", "off_to_on_ctrl"),
                    f("held_out", "refi_wall", "on_to_off_sold") + f("held_out", "refi_wall", "on_to_off_ctrl")),
        "crm_hist": sum(f(sm, "refi_wall", k) for sm in ("primary", "held_out") for k in ("off_to_on_sold", "on_to_off_sold")),
        "crm_live": int((top.exploratory_refi_wall_4_10y.astype(bool) != top.rw0.astype(bool)).sum()),
        "fu_new": len(new), "fu_new_outer": int((new.sib_bbl.str[0] != "1").sum()), "fu_new_mn": int((new.sib_bbl.str[0] == "1").sum()),
        "fu_new_bought": int((new.side == "sponsor bought").sum()),
        "fu_on_sold": f("follow_up", "sibling_sale_win", "off_to_on_sold"), "fu_on_ctrl": f("follow_up", "sibling_sale_win", "off_to_on_ctrl"),
        "live_gone": len(d["olive"]), "live_left": int(d["olive_n"]),
        "live_top_ok": bool(len(d["olive"]) == 0 or d["olive"].severity.max() < d["olive_top_min"]),
    }


def onoff(on, off):
    return "on for %d buildings%s" % (on, "" if off == 0 else ", off for %d" % off)


def office_verdict_text(O):
    """The correction's effect on verdicts, in words (mirrored in verify_calibration.py)."""
    v = O["vch"]
    prim = v[(v["sample"] == "primary") & ~v.verdict_before.str.startswith("exploratory")]
    head = ("no control turns out to have sold" if O["ctrl_fail"] == 0 else
            "%d of the %s controls turn out to have sold" % (O["ctrl_fail"], "{:,}".format(O["n_ctrl"])))
    head += ", no sale date moves" if O["t0_moved"] == 0 else ", %d sale dates move" % O["t0_moved"]
    head += " and no primary verdict changes" if len(prim) == 0 else " and %d primary verdicts change" % len(prim)
    if not len(v):
        return head + ", nor does any other verdict"
    return head + ". %s: %s" % ("One other verdict changes" if len(v) == 1 else "%d verdicts change" % len(v), "; ".join(
        "the %s row \"%s\" moves from %sx (%s) to %sx (%s)" % (
            {"primary": "primary", "held_out": "held-out", "follow_up": "follow-up"}[r.sample], r.trigger, x2(r.lift_before),
            r.verdict_before, x2(r.lift_after), r.verdict_after) for r in v.itertuples()))


SWEEP_AXIS = {"A": "Axis A", "B2": "Axis B2"}


def sweep_label(r):
    return "%s%s" % (r["label"], " (current: `%s`)" % r["current_rule"] if isinstance(r["current_rule"], str) else "")


def sweep_cell_row(r):
    """One row of the sweep's best-cells table (mirrored in verify_calibration.py)."""
    return "| %s | %s | %d/%d vs %d/%d | %sx [%s, %s] | %s | %s |" % (
        SWEEP_AXIS[r["axis"]], sweep_label(r), r["a_sold_trig"], r["a_sold_trig"] + r["b_sold_not"], r["c_unsold_trig"],
        r["c_unsold_trig"] + r["d_unsold_not"], x2(r["lift"]), x2(r["lift_ci_lo"]), x2(r["lift_ci_hi"]), p4(r["fisher_p"]),
        p4(r["p_familywise"]))


def sweep_winner_row(w):
    """One row of the sweep's held-out table (mirrored in verify_calibration.py)."""
    return "| %s | %s | %d/%d vs %d/%d, %sx [%s, %s], p %s, family-wise p %s | %d/%d vs %d/%d, %sx [%s, %s], p %s, Holm p %s | **%s** |" % (
        SWEEP_AXIS[w["axis"]], w["label"], w["p_a_sold_trig"], w["p_n_sold"], w["p_c_unsold_trig"], w["p_n_unsold"], x2(w["p_lift"]),
        x2(w["p_lift_ci_lo"]), x2(w["p_lift_ci_hi"]), p4(w["p_fisher_p"]), p4(w["p_familywise"]), w["h_a_sold_trig"], w["h_n_sold"],
        w["h_c_unsold_trig"], w["h_n_unsold"], x2(w["h_lift"]), x2(w["h_lift_ci_lo"]), x2(w["h_lift_ci_hi"]), p4(w["h_fisher_p"]),
        p4(w["h_holm_p"]), w["verdict"])


def sweep_shown(g):
    """Cells the brief lists: per axis the 5 strongest positive cells, then the 2 strongest negative ones."""
    el = g[g.eligible.astype(bool)]
    out = []
    for ax in ("A", "B2"):
        e = el[el.axis == ax]
        out.append(e[e.z > 0].sort_values(["z", "n_triggered", "grid_order"], ascending=[False, False, True]).head(5))
        out.append(e[e.z < 0].sort_values(["z", "n_triggered", "grid_order"], ascending=[True, False, True]).head(2))
    return pd.concat(out)


SWEEP_BLANK = ["lift", "lift_ci_lo", "lift_ci_hi", "odds_ratio", "or_ci_lo", "or_ci_hi", "z"]


def sweep_csv(g):
    """sweep_grid as written to sweep_grid.csv: a rule that no primary building triggers gets a blank lift, odds ratio
    and z (the +0.5 correction would print a number with no meaning). Mirrored in verify_calibration.py."""
    out = g.copy()
    n = out.a_sold_trig + out.b_sold_not + out.c_unsold_trig + out.d_unsold_not
    out.loc[(out.n_triggered == 0) | (out.n_triggered == n), SWEEP_BLANK] = float("nan")
    return out


def need(ok, what):
    if not ok:
        raise RuntimeError("sweep text no longer matches the data: %s" % what)


def sweep_facts(d):
    """Every number the sweep text quotes. The prose states facts (which rule won, which sign beats the search);
    each is checked here, so a different result stops the build instead of printing a wrong sentence."""
    g, w = d["sweep"], d["sweep_w"].set_index("axis")
    c = g.set_index("cell_id")
    el = g[g.eligible.astype(bool)]
    elA = el[el.axis == "A"]
    R = d["repl"].set_index("trigger_id")
    neg = el[el.z < 0].sort_values("z").iloc[0]
    lowA = elA.sort_values(["z", "grid_order"]).iloc[0]
    top_lift = el.sort_values(["lift", "z"], ascending=[False, False]).iloc[0]
    bands = el[el.family.isin(["refi_all", "refi_mtge"])]
    beat = bands[bands.p_familywise < 0.05]
    band_hi = lambda cid: int(cid.split(",")[1].rstrip("]"))
    curve = [(k, c.loc["A2:sum>=%d" % k]) for k in (1, 2, 3, 5, 10)]
    lh, an, sa, s3 = c.loc["B2c:15y"], c.loc["B2d:refi AND NOT hold"], c.loc["A5:composite k=3"], c.loc["A2:sum>=3"]
    hr = R.loc["B2_hold"]
    mir_h = ((hr.n_sold - hr.a_sold_trig) / hr.n_sold) / ((hr.n_unsold - hr.c_unsold_trig) / hr.n_unsold)
    mir_p = (lh.b_sold_not / (lh.a_sold_trig + lh.b_sold_not)) / (lh.d_unsold_not / (lh.c_unsold_trig + lh.d_unsold_not))
    X = {"g": g, "w": w, "c": c, "n": len(g), "n_a": int((g.axis == "A").sum()), "n_b": int((g.axis == "B2").sum()),
         "n_cur": int(g.current_rule.notna().sum()), "n_blank": int((g.n_triggered == 0).sum()),
         "neg": neg, "lowA": lowA, "top_lift": top_lift, "n_beat": len(beat), "n_bands": len(bands), "curve": curve,
         "lh": lh, "an": an, "sa": sa, "s3": s3, "hold_h": hr, "mir_h": mir_h, "mir_p": mir_p,
         "c1_h": R.loc["A_c1", "lift"], "refi_h": R.loc["B2_refi", "lift"],
         "commit": d["sweep_commit"], "dob": d["dobhaz"], "d_primary": int(d["d_primary"]), "n_primary": len(d["features"])}
    A, B = w.loc["A"], w.loc["B2"]
    need(set(w.index) == {"A", "B2"} and A.cell_id == "A2:sum>=3" and B.cell_id == "B2a:[4,10]", "winners")
    need((w.verdict == "FAIL (KILL)").all() and A.p_familywise >= 0.05 and B.p_familywise < 0.05, "held-out verdicts / search")
    need(A.known_before == "A_sev3" and B.known_before == "B2_refi" and X["n_cur"] == 8, "known rows")
    need(max(curve, key=lambda kr: kr[1].z)[0] == 3, "sum peaks at 3")
    need((elA.z >= 0).all() and lowA.cell_id == "A1:E1>=1", "no wrong-signed Axis A rule")
    need(neg.cell_id == "B2c:15y" and neg.p_familywise < 0.05, "long hold is the strongest negative rule")
    need(top_lift.cell_id == "B2d:refi AND NOT hold" and an.z < B.p_z and an.p_familywise < 0.05, "refi AND NOT hold")
    need(-lh.z > B.p_z, "mirror of long hold outranks the wall on z")
    need(all(band_hi(x) >= 10 for x in beat.cell_id), "bands that beat the search all reach back 10+ years")
    need(X["d_primary"] == 0 and c.loc["A4:sources>=3", "n_triggered"] == 0, "DOB hazardous never fires in the primary sample")
    need(sa.n_triggered - s3.n_triggered > 0, "signal_A adds buildings to the sum")
    return X


def sweep_md(d):
    X = sweep_facts(d)
    w, c = X["w"], X["c"]
    A, B, lh, an, lowA, sa, s3 = w.loc["A"], w.loc["B2"], X["lh"], X["an"], X["lowA"], X["sa"], X["s3"]
    H = lambda cid: c.loc[cid]
    L = ["### Post-hoc sweep of cut points, signs and combining rules (Addendum B)", "",
         "None of the cut points came from data or from a primary source: the Axis A rule, the 4-10 year refinancing wall, "
         "the $1M floor and the window come from the spec (the Axis A rule was its example), and the 15-year long hold was "
         "chosen at pre-registration. Addendum B was committed in %s before the grid was run on the real sold / unsold labels "
         "(one table of the Axis A sum by cohort had been looked at while answering the question; the addendum lists it). It "
         "tried %d rules on the primary sample, %d of them the pre-registered ones. Axis A, %d rules: each component alone at "
         "1, 2, 3, 5 and 10 filings; the sum ECB (any class) + DOB hazardous + HPD Class C; the same sum with ECB Class 1 "
         "only; filings from at least 2 or all 3 sources (the multiplicative form); and the current composite at other cut "
         "points. Axis B2, %d rules: refinancing bands from 2-7 to 5-12 years, for any financing and for MTGE only; no $1M+ "
         "deed in 3, 5, 10 or 15 years; and three ways of combining the refinancing wall with long hold. Each rule carries a "
         "family-wise p from 10,000 shuffles of the sold / unsold labels: the share of shuffles in which some rule of the "
         "same axis looks at least as strong. Below 0.05 a rule beats the search; above it, luck alone could produce a rule "
         "this strong. The strongest positive rule per axis was then tested once on the %d held-out sales. Axis B1 was not "
         "swept (38 linked sales). The pre-registered verdicts above are unchanged; everything here is post-hoc." % (
             X["commit"], X["n"], X["n_cur"], X["n_a"], X["n_b"], int(A.h_n_sold)), ""]
    L += ["**Result: the strongest rule for each axis is one the pre-registration already used, and on the held-out sales "
          "neither passes the kill-test.**", ""]
    L += ["| Axis | Strongest rule (picked on the primary sample) | Primary: SOLD vs UNSOLD triggered, lift [95% CI] | "
          "Held-out: SOLD vs UNSOLD triggered, lift [95% CI], p and Holm p over the two tests | Kill-test on held-out |", "|---|---|---|---|---|"]
    L += [sweep_winner_row(r) for _, r in d["sweep_w"].iterrows()]
    L += [""]
    L += [
        "- **Why 3 for Axis A:** the sum ECB + DOB hazardous + HPD Class C reads %s. Three is the peak, but the peak does not "
        "beat the search: family-wise p %s, so about 1 in %d label shuffles produce an Axis A rule at least this strong. On "
        "the held-out sales it reads %sx (p %s), below the 1.5x floor. It is the existing `%s` row, so this held-out number "
        "was in the brief before the sweep." % (
            sweep_curve_text(X["curve"]),
            p4(A.p_familywise), int(round(1 / A.p_familywise)), x2(A.h_lift), p4(A.h_fisher_p), A.known_before),
        "- **Axis A signs:** no Axis A rule points the wrong way; the lowest is %s at %sx (%d/150 vs %d/200). What association "
        "there is sits in HPD Class C (%sx at 1 filing, %sx at 5); ECB filings of any class read %sx at 1. The Class 1 / stop-work "
        "prong of `signal_A` adds %d buildings (%d sales, %d controls) to the sum, which is why `signal_A` (%sx) reads below "
        "the sum alone (%sx). On the held-out sales ECB Class 1 / stop work >= 1 read %sx (replication above), so it stays "
        "a lead to test." % (
            lowA.label, x2(lowA.lift), int(lowA.a_sold_trig), int(lowA.c_unsold_trig), x2(H("A1:H>=1").lift),
            x2(H("A1:H>=5").lift), x2(H("A1:E>=1").lift), int(sa.n_triggered - s3.n_triggered),
            int(sa.a_sold_trig - s3.a_sold_trig), int(sa.c_unsold_trig - s3.c_unsold_trig), x2(sa.lift), x2(s3.lift), x2(X["c1_h"])),
        "- **Sum vs. product:** a product of counts fires only when every source in it has a filing. ECB x DOB x HPD never "
        "fires in the primary sample: DOB hazardous-type violations are rare (%s in Manhattan from %s to %s) and none of the "
        "%d primary buildings had one in its window. ECB x HPD Class C, i.e. filings from both, reads %sx on %d buildings (with "
        "DOB absent, the buildings of the \"at least 2 sources\" rule), below the sum's %sx. The sum is the stronger form "
        "here, though neither passes." % (
            "{:,}".format(X["dob"][0]), pd.to_datetime(X["dob"][1]).date(), pd.to_datetime(X["dob"][2]).date(), X["n_primary"],
            x2(H("A4:sources>=2").lift), int(H("A4:sources>=2").n_triggered), x2(s3.lift)),
        "- **Axis B2 cut points:** the strongest rule is the current refinancing wall (last financing of any type 4-10 years "
        "before), and it beats the search (family-wise p %s). %d of the %d refinancing bands do; each of them reaches back 10 "
        "or 12 years, and no band ending at 7 or 8 years does. On the held-out sales the wall reads %sx (p %s): a real but "
        "modest association, below the 1.5x floor. It is the existing `%s` row, so this held-out number was in the brief "
        "before the sweep." % (p4(B.p_familywise), X["n_beat"], X["n_bands"], x2(B.h_lift), p4(B.h_fisher_p), B.known_before),
        "- **Axis B2 signs:** long hold points the wrong way, by more than the search explains: no $1M+ deed in the 15 years "
        "before reads %sx (%d/150 vs %d/200, family-wise p %s), and %sx on the held-out sales (replication above). Its "
        "mirror image, a $1M+ deed within the 15 years before, reads %sx (%d/150 vs %d/200), as strong as the refinancing "
        "wall on the primary sample (z %s against %s). The mirror was not a rule of its own in the grid, so it was not "
        "tested; from the held-out counts already above (%d/%d vs %d/%d for long hold) it reads %sx there, below the 1.5x "
        "floor." % (
            x2(lh.lift), int(lh.a_sold_trig), int(lh.c_unsold_trig), p4(lh.p_familywise), x2(X["hold_h"].lift), x2(X["mir_p"]),
            int(lh.b_sold_not), int(lh.d_unsold_not), "%.2f" % -lh.z, "%.2f" % B.p_z, int(X["hold_h"].a_sold_trig),
            int(X["hold_h"].n_sold), int(X["hold_h"].c_unsold_trig), int(X["hold_h"].n_unsold), x2(X["mir_h"])),
        "- **Combining rules:** B2 as registered (refinancing OR long hold) reads %sx because it joins a positive and a "
        "negative piece. The refinancing wall without long hold (refinancing 4-10 years ago AND a $1M+ deed within 15 years) "
        "reads %sx (%d/150 vs %d/200, family-wise p %s), the highest lift of any eligible rule. It ranks below the wall on z "
        "(%s against %s), so it was not the pick and was not tested. Both of its parts have already been read on the "
        "held-out sales (%sx and %sx), so a clean test needs a fresh sample of sales outside this frame." % (
            x2(H("B2d:refi OR hold").lift), x2(an.lift), int(an.a_sold_trig), int(an.c_unsold_trig), p4(an.p_familywise),
            "%.2f" % an.z, "%.2f" % B.p_z, x2(X["refi_h"]), x2(X["hold_h"].lift)),
        ""]
    L += ["The five strongest positive rules per axis, then the two strongest negative ones where any exist (eligible rules "
          "only: at least 10 buildings triggered and 10 not; family-wise p over the axis's grid). No eligible Axis A rule has "
          "a negative z. \"All filings\" in a rule's name means ECB + DOB hazardous + HPD C. Every rule is in "
          "`sweep_grid.csv`; for the %d rules that no primary building triggers, their lift, odds ratio and z are left "
          "blank there." % X["n_blank"], "",
          "| Axis | Rule | SOLD vs UNSOLD triggered | Lift [95% CI] | Fisher p | Family-wise p |", "|---|---|---|---|---|---|"]
    L += [sweep_cell_row(r) for _, r in sweep_shown(d["sweep"]).iterrows()]
    L += [""]
    return L


def sweep_curve_text(curve):
    """'1.19x at 1 filing, 1.42x at 2, ... and 1.50x at 10' (mirrored in verify_calibration.py)."""
    parts = ["%sx at %d%s" % (x2(r.lift), k, " filing" if i == 0 else "") for i, (k, r) in enumerate(curve)]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def sweep_html(d):
    """Post-hoc sweep card: the held-out test of the winners and the strongest rules."""
    X = sweep_facts(d)
    w = d["sweep_w"].copy()
    A = X["w"].loc["A"]
    w["axis_f"] = w.axis.map(SWEEP_AXIS)
    w["prim_f"] = ["%d/%d vs %d/%d, %sx [%s, %s], p %s, family-wise p %s" % (
        r.p_a_sold_trig, r.p_n_sold, r.p_c_unsold_trig, r.p_n_unsold, x2(r.p_lift), x2(r.p_lift_ci_lo), x2(r.p_lift_ci_hi),
        p4(r.p_fisher_p), p4(r.p_familywise)) for r in w.itertuples()]
    w["held_f"] = ["%d/%d vs %d/%d, %sx [%s, %s], p %s, Holm p %s" % (
        r.h_a_sold_trig, r.h_n_sold, r.h_c_unsold_trig, r.h_n_unsold, x2(r.h_lift), x2(r.h_lift_ci_lo), x2(r.h_lift_ci_hi),
        p4(r.h_fisher_p), p4(r.h_holm_p)) for r in w.itertuples()]
    sh = sweep_shown(d["sweep"]).copy()
    sh["axis_f"] = sh.axis.map(SWEEP_AXIS)
    sh["cell_f"] = [sweep_label(r).replace("`", "") for _, r in sh.iterrows()]
    sh["counts_f"] = ["%d/%d vs %d/%d" % (r.a_sold_trig, r.a_sold_trig + r.b_sold_not, r.c_unsold_trig, r.c_unsold_trig + r.d_unsold_not)
                      for r in sh.itertuples()]
    sh["lift_f"] = ["%sx [%s, %s]" % (x2(r.lift), x2(r.lift_ci_lo), x2(r.lift_ci_hi)) for r in sh.itertuples()]
    sh["p_f"], sh["pfw_f"] = sh.fisher_p.map(p4), sh.p_familywise.map(p4)
    return "".join([
        "<h2>Post-hoc sweep of cut points, signs and combining rules</h2><div class=\"card\">",
        "<p><b>Labeled post-hoc; no verdict changes.</b> %d rules (%d of them the pre-registered ones; %d for Axis A, %d for "
        "Axis B2) were tried on the primary sample, each with a family-wise p from 10,000 label shuffles, and the strongest "
        "positive rule per axis was tested once on the held-out sales (design committed in %s before the grid was run on the "
        "real labels).</p>" % (X["n"], X["n_cur"], X["n_a"], X["n_b"], html.escape(X["commit"])),
        table_html(w, [("axis_f", "Axis"), ("label", "Strongest rule"), ("prim_f", "Primary sample"), ("held_f", "Held-out sales"),
                       ("__verdict", "Kill-test on held-out")]),
        "<p>The strongest rule for each axis is one the pre-registration already used, and neither passes on the held-out "
        "sales; the Axis A "
        "peak at 3 filings does not beat the search (family-wise p %s). No Axis A rule points the wrong way. Long hold does "
        "(%sx, family-wise p %s); its mirror, a $1M+ deed within 15 years, reads %sx on the primary sample and %sx on the held-out counts. The "
        "refinancing wall without long hold reads %sx (%d/150 vs %d/200) and is untested.</p>" % (
            p4(A.p_familywise), x2(X["lh"].lift), p4(X["lh"].p_familywise), x2(X["mir_p"]), x2(X["mir_h"]), x2(X["an"].lift),
            int(X["an"].a_sold_trig), int(X["an"].c_unsold_trig)),
        table_html(sh, [("axis_f", "Axis"), ("cell_f", "Rule"), ("counts_f", "SOLD vs UNSOLD triggered"), ("lift_f", "Lift [95% CI]"),
                        ("p_f", "Fisher p"), ("pfw_f", "Family-wise p")], num=("p_f", "pfw_f")),
        "<p class=\"note\">Family-wise p = the share of 10,000 label shuffles in which some rule of the same axis looks at "
        "least as strong. \"All filings\" means ECB + DOB hazardous + HPD C. Every rule is in sweep_grid.csv.</p></div>"])


def brief_md(d):
    s, r = d["stats"], d["repl"]
    P = s[s.tier == "primary"].set_index("trigger_id")
    S = s[s.tier == "secondary"].set_index("trigger_id")
    R = r.set_index("trigger_id")
    A, B1, B2, AB = P.loc["A"], P.loc["B1"], P.loc["B2"], P.loc["A_AND_B"]
    n_sold = int(d["cohort_n"].set_index("cohort").loc["SOLD", "n"])
    n_unsold = int(d["cohort_n"].set_index("cohort").loc["UNSOLD", "n"])
    fun = d["funnel"]
    deeds = int(fun.iloc[0]["docs_remaining"])
    elig = int(fun[fun.rule.str.startswith("Deduplicate")].iloc[0]["bbls_remaining"])
    pool = int(fun[fun.rule.str.startswith("Scope")].iloc[0]["bbls_remaining"])
    cov = d["cov"].set_index("prefix")
    ko_cov = (cov.loc[["K", "O"], "hpd_registered"].sum() / cov.loc[["K", "O"], "eligible_lots"].sum())
    link = d["link"]
    lk = {(a, b): n for a, b, n in link[["cohort", "registration_reflects", "n"]].itertuples(index=False)}
    sold_reg = sum(n for (c_, rr), n in lk.items() if c_ == "SOLD" and rr != "NO HPD REGISTRATION")
    sold_valid = sum(n for (c_, rr), n in lk.items() if c_ == "SOLD" and rr.startswith("SELLER"))
    sold_buyer_name = sum(n for (c_, rr), n in lk.items() if c_ == "SOLD" and rr.startswith("BUYER"))
    sold_buyer_date = sum(n for (c_, rr), n in lk.items() if c_ == "SOLD" and rr.startswith("LIKELY BUYER"))
    reg_total = int(sum(n for (c_, rr), n in lk.items() if rr != "NO HPD REGISTRATION"))
    sib = d["sibs"].set_index("cohort")
    mega = d["mega"]
    cl = d["clusters"]
    nonmega = cl[~cl.is_mega]
    multi_bldg = int(sib["with_sib"].sum())
    spot, live, pages = d["spot"], d["live"], d["pages"]
    n_yes = int((spot.publicly_credited_to_bkrea == "yes").sum())
    no_addr_pages = int((pages.address_like_strings <= 2).sum())
    pos_ctrl = ", ".join(pages.loc[pages.positive_control_500_columbus_ave.astype(bool), "url"]) or "none"
    ho_n_sold = int(R.loc["A", "n_sold"]); ho_n_unsold = int(R.loc["A", "n_unsold"])
    lo_area, hi_area = float(d["params_ctrl"]["ctrl_bldgarea_p5"]), float(d["params_ctrl"]["ctrl_bldgarea_p95"])
    ot = d["ownertype"]
    crm = d["crm"]
    hist = crm[crm.row_type == "historical_sale"]
    n_hist = len(hist)
    credited = hist[hist.publicly_credited_to_bkrea == "yes"]

    def otn(c_, t):
        x = ot[(ot.cohort == c_) & (ot.ot == t)]
        return int(x.n.iloc[0]) if len(x) else 0

    L = []
    L += ["# Point-in-Time Origination Calibration: Kill-Test Brief", "",
          "Manhattan multifamily and mixed-use (building classes C, D, S) | sales recorded 2025-01-01 to 2026-10-31 | "
          "built 2026-12-14 from NYC Open Data | pre-registered in `PREREGISTRATION.md` before any feature was computed", ""]
    L += ["## Verdict up front", "",
          "**No axis passes the pre-registered kill-test (lift of at least 2.5x with p < 0.05 and 10 or more triggered "
          "buildings).** Building distress is the only primary signal with a positive association, and it is modest: "
          "%sx in the primary sample (p = %s, WEAK / MIXED) and %sx on %d held-out sales the analysis had never seen "
          "(p = %s). Sponsor spillover and capital pressure fail as specified. The one sub-signal worth carrying forward "
          "is the 4-10 year financing vintage (\"refinancing wall\"): %sx in-sample and %sx held out (p = %s), still well "
          "below the 2.5x bar. In plain terms, on sales the analysis had not seen, a flagged building was about %s-%s times "
          "as likely to sell as the average building, not 2.5 times. These signals can help order a call list; they do not "
          "by themselves find deals."
          % (x2(A.lift), p4(A.fisher_p), x2(R.loc["A", "lift"]), ho_n_sold, p4(R.loc["A", "fisher_p"]),
             x2(S.loc["B2_refi", "lift"]), x2(R.loc["B2_refi", "lift"]), p4(R.loc["B2_refi", "fisher_p"]),
             x2(min(R.loc["A", "lift"], R.loc["B2_refi", "lift"])), x2(max(R.loc["A", "lift"], R.loc["B2_refi", "lift"]))), ""]
    L += ["| Axis | Verdict | Lift (SOLD rate / UNSOLD rate) | Fisher p | Why |", "|---|---|---|---|---|",
          "| Axis A: Building Distress | **%s** | %sx | %s | Positive but CI touches 1.0 in-sample; %sx (p = %s) held out |" % (
              A.verdict, x2(A.lift), p4(A.fisher_p), x2(R.loc["A", "lift"]), p4(R.loc["A", "fisher_p"])),
          "| Axis B1: Sponsor Cross-Portfolio Spillover | **%s** | %sx | %s | Negative; testable on only %d SOLD buildings, and biased by HPD keeping only current registrations (see caveats) |" % (
              B1.verdict, x2(B1.lift), p4(B1.fisher_p), int(B1.n_sold)),
          "| Axis B2: ACRIS Mortgage/Hold Pressure | **%s** | %sx | %s | Long-hold half fires for %s of buildings and points the wrong way; refinancing-wall half is positive (exploratory) |" % (
              B2.verdict, x2(B2.lift), p4(B2.fisher_p), pct((S.loc["B2_hold", "a_sold_trig"] + S.loc["B2_hold", "c_unsold_trig"]) / (S.loc["B2_hold", "n_sold"] + S.loc["B2_hold", "n_unsold"]))),
          "| A + B Combined | **%s** | %sx | %s | Inherits B1's bias and B2's breadth |" % (AB.verdict, x2(AB.lift), p4(AB.fisher_p)), ""]
    F = fu_facts(d)
    L += ["**Post-hoc follow-up (does a sponsor's recent sale of another building make this one *less* likely to sell?):** "
          "pre-registered before the data that decides it was pulled and run on held-out sales only, it is **%s**: %sx (p = %s), the opposite "
          "direction and not significant, on the %d of %d held-out sales that could be linked to a sponsor. It does not change "
          "the B1 verdict. Details below the held-out replication." % (
              F["H"].verdict, x2(F["H"].lift), p4(F["H"].fisher_p), F["val_sold"], F["n_sold"]), ""]
    O = office_facts(d)
    L += ["**Data correction (2026-12-14), made after the first run:** ACRIS files some Manhattan deeds and mortgages under "
          "another borough's recording office, and the first run read Manhattan's office only. With every office included, "
          "%s. Every number in this brief includes the correction; before-and-after values are in *Correction: documents "
          "filed under other ACRIS recording offices*, below the follow-up." % office_verdict_text(O), ""]
    SX = sweep_facts(d)
    W = SX["w"]
    L += ["**Post-hoc sweep of cut points, signs and combining rules:** of %d rules tried on the primary sample (%d of them "
          "the pre-registered ones), the strongest for each axis is one the pre-registration already used: %s (the sum part of "
          "`signal_A`) for Axis A and %s (the refinancing wall) for Axis B2. "
          "On the held-out sales they read %sx and %sx, so both FAIL (KILL) under the kill-test rule, and the Axis A peak at 3 "
          "filings does not beat the search (family-wise p %s). No Axis A component points the wrong way; long hold does, by "
          "more than the search explains. The refinancing wall without long hold reads %sx on the primary sample and is "
          "untested; it needs a fresh sample. Details in *Post-hoc sweep*, below the follow-up." % (
              SX["n"], SX["n_cur"], W.loc["A", "label"], W.loc["B2", "label"], x2(W.loc["A", "h_lift"]),
              x2(W.loc["B2", "h_lift"]), p4(W.loc["A", "p_familywise"]), x2(SX["an"].lift)), ""]

    L += ["## Calibration results (pre-registered primary tests, then exploratory components)", "",
          "Primary sample: %d SOLD vs %d matched UNSOLD. \"linked\" = buildings whose HPD registration is valid at T0 "
          "(%d SOLD, %d UNSOLD). Lift = SOLD trigger rate / UNSOLD trigger rate (Katz 95%% CI). Odds ratio with Woolf "
          "95%% CI. P(sale) = Bayes-adjusted annual sale probability for a triggered building at a 2.0%% base rate."
          % (n_sold, n_unsold, int(B1.n_sold), int(B1.n_unsold)), "",
          "| Trigger | Population (SOLD / UNSOLD) | SOLD rate | UNSOLD rate | Relative lift [95% CI] | Odds ratio [95% CI] | Fisher p | Holm p | P(sale) if triggered | Verdict |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for _, row in s.iterrows():
        L.append(results_row(row))
    L += ["", "Bayes adjustment for case-control sampling (base rate pi = 0.02 per year): "
          "`P(sale | trigger) = r1*pi / (r1*pi + r0*(1 - pi))`, with r1 = SOLD trigger rate and r0 = UNSOLD trigger rate. "
          "Example, Axis A: %s x 0.02 / (%s x 0.02 + %s x 0.98) = %s, versus %s for an untriggered building." % (
              "%.4f" % A.sold_rate, "%.4f" % A.sold_rate, "%.4f" % A.unsold_rate, prob(A.p_sale_given_trigger),
              prob(A.p_sale_given_no_trigger)),
          "", "Rows below the four primary tests are exploratory: they carry no verdict and were not used to choose anything. "
          "Size-adjusted (Mantel-Haenszel, building-size terciles) odds ratio for Axis A: %s." % x2(float(A.mh_or_size_adjusted)), ""]

    L += ["### Held-out replication (added after the primary verdicts; definitions unchanged)", "",
          "The primary sample used 150 of the %d eligible SOLD buildings. The other %d were never examined; they were matched "
          "to %d fresh controls with the same procedure and seed, and every trigger that does not need HPD links was re-run "
          "with the pre-registered definitions. This cannot change a verdict above. It shows which in-sample results hold up."
          % (pool, ho_n_sold, ho_n_unsold), "",
          "| Trigger | SOLD rate | UNSOLD rate | Lift [95% CI] | Fisher p | Same rule applied | In-sample lift | Same direction |",
          "|---|---|---|---|---|---|---|---|"]
    for _, row in r.iterrows():
        L.append(repl_row(row))
    L += ["", "Effects shrink out of sample (the usual winner's-curse pattern): refinancing wall %sx -> %sx, Axis A %sx -> %sx. "
          "Long hold is negative in both samples: long-held buildings sell less, not more. ECB Class-1 / stop-work alone was flat "
          "in-sample (%d triggered) but %sx held out; treat that as a lead to test, not a finding."
          % (x2(S.loc["B2_refi", "lift"]), x2(R.loc["B2_refi", "lift"]), x2(A.lift), x2(R.loc["A", "lift"]),
             int(S.loc["A_c1", "n_triggered"]), x2(R.loc["A_c1", "lift"])), ""]
    sl, fx = d["slice"], d["covfix"]
    n_chg = int(fx.changed.sum())
    if sl.get("slice_lo"):
        L += ["**Coverage correction (2026-12-14).** %d of the %s held-out windows (%d sales, %d controls) began up to %d days "
              "before the Manhattan violation pulls, which started at the primary sample's earliest window (%s). The missing "
              "days, %s to %s, were pulled for the same three datasets (%s ECB, %s DOB hazardous-type and %s HPD Class C "
              "filings). %s" % (
                  sl["early"][0], "{:,}".format(ho_n_sold + ho_n_unsold), sl["early"][1], sl["early"][2], sl["early"][3], sl["union_lo"],
                  sl["slice_lo"], sl["slice_hi"], "{:,}".format(sl["n_ecb"]), "{:,}".format(sl["n_dob"]), "{:,}".format(sl["n_hpd"]),
                  ("None of them falls inside any held-out building's window, so this correction changed no replicated "
                   "number and nothing in the CRM file." if sl["in_window"] == 0 and n_chg == 0 else
                   "%d of them fall inside a held-out window; %d replicated triggers changed (table `replication_coverage_fix` "
                   "has before and after)." % (sl["in_window"], n_chg))), ""]

    H, HS = F["H"], F["HS"]
    L += ["### Post-hoc follow-up: does a sibling sale predict *fewer* sales? (held-out only; pre-registered in Addendum A)", "",
          "**Labeled post-hoc; the Axis B1 verdict above (%s) is unchanged.** B1 came out at %sx, below 1, which raised the "
          "reverse reading: a sponsor that recently sold another building has cash from that sale, so it may be *less* likely "
          "to sell this one. Because the idea came after the in-sample result, it was written into "
          "`PREREGISTRATION.md` (Addendum A, commit 7e99860) with a fixed decision rule before the data that decides it was "
          "pulled, and tested only on the %d held-out sales and their %d controls. In-sample, the sibling-deed part of B1 had "
          "already pointed the other way (%sx, p = %s); the %sx came from sibling violations, which this test leaves out." % (
              B1.verdict, x2(B1.lift), F["n_sold"], F["n_ctrl"], x2(S.loc["B1_deed", "lift"]), p4(S.loc["B1_deed", "fisher_p"]),
              x2(B1.lift)), "",
          "Trigger `sibling_sale_win`: a linked, non-quarantined sibling (same HPD head officer or managing agent at the same "
          "business address, any borough) had an ACRIS deed of $1M+ recorded inside the subject's window [T0-545d, T0-180d]. "
          "Decision rule, fixed in advance: SUPPORTED needs lift <= 0.40 and Fisher p < 0.05; lift < 1 with p < 0.05 but above "
          "0.40 is DIRECTION CONFIRMED, WEAK; fewer than 10 linked held-out sales or fewer than 10 triggered buildings is NOT "
          "TESTABLE; anything else is NOT SUPPORTED. The sponsor-side version is tested the same way only if 10 or more "
          "buildings trigger; otherwise only its counts are reported.", "",
          "| Test (held-out, linked buildings) | SOLD rate | UNSOLD rate | Lift [95% CI] | Odds ratio [95% CI] | Fisher p | Pre-registered decision |",
          "|---|---|---|---|---|---|---|",
          fu_row(H), fu_row(HS), "",
          "**Result: %s.** Buildings whose sponsor had a sibling sale in the window sold *more* often, not less (%s vs %s), but "
          "the interval runs from %s to %s and p = %s, so the data neither support the hypothesis nor establish the opposite. "
          "Being post-hoc and not significant, the %sx is not a signal to use either. Before the recording-office correction "
          "below, the same test gave %sx (p = %s, %s); the correction found %d more in-window sibling deeds (%d of them sponsor "
          "purchases), and the decision is the same." % (
              H.verdict, pct(H.sold_rate), pct(H.unsold_rate), x2(H.lift_ci_lo), x2(H.lift_ci_hi), p4(H.fisher_p), x2(H.lift),
              x2(O["fu"].lift_before), p4(O["fu"].fisher_p_before), O["fu"].verdict_before, O["fu_new"], O["fu_new_bought"]), "",
          "- **How many buildings could be linked:** %d of the %d held-out sales (%s). %d are HPD-registered, but for most of "
          "them the registration already reflects the buyer. %d of the %d controls are registered and usable. %d of the %d "
          "linked sales and %d of the %d linked controls have at least one sibling (%s distinct sponsor keys, %d of them "
          "quarantined for covering more than 50 buildings; %s sibling lots, %s outside Manhattan)." % (
              F["val_sold"], F["n_sold"], pct(F["val_sold"] / F["n_sold"]), F["reg_sold"], F["val_ctrl"], F["n_ctrl"],
              F["sib_sold"], F["val_sold"], F["sib_ctrl"], F["val_ctrl"], "{:,}".format(F["keys"]),
              F["mega"], "{:,}".format(F["sib_lots"]), "{:,}".format(F["sib_outer"])),
          "- **What the sibling sales were:** %d distinct deeds fell inside a window (%d subject-sibling-deed rows; %s). "
          "Matching the ACRIS grantor and grantee names against the owner on the sibling's current HPD registration, the "
          "sponsor was the **buyer** on %d, the **seller** on %d, and %d are unclear. Only %d buildings (%s and %s) had a "
          "sponsor-side sale in the window, below the 10 the rule needs, so that version is counts only." % (
              F["n_deeds"], F["n_rows"], "all on Manhattan siblings" if F["n_outer_deeds"] == 0 else
              "%d on a sibling outside Manhattan" % F["n_outer_deeds"], F["bought"], F["sold"], F["unclear"], int(HS.n_triggered),
              plural(int(HS.a_sold_trig), "sale"), plural(int(HS.c_unsold_trig), "control")),
          "- **The HPD caveat, restated:** HPD keeps only each building's current registration. A sale can be linked only while "
          "the seller's registration is still on file, which left %d of the %d held-out sales out and makes the %d that remain "
          "a non-random group. And a sibling the sponsor sold is usually re-registered by its buyer and drops out of the "
          "sponsor's cluster, so the sibling sales this test can see are mostly purchases (%d of %d deeds) and the sponsor-side "
          "sales the idea is about are nearly invisible. Answering it properly needs dated registration snapshots or an owner "
          "map (Day 1 spec, item 5)." % (
              F["n_sold"] - F["val_sold"], F["n_sold"], F["val_sold"], F["bought"], F["n_deeds"]),
          "- **Other limits:** %d of the %d subject-sibling pairs with an in-window deed are linked only through a shared "
          "managing agent, so a \"sibling\" is often another client of the same manager rather than the same owner (the same "
          "key rule as B1). Timing: the held-out sales' own HPD contacts and deed parties had been pulled for the CRM file "
          "before Addendum A was written, so the number of linkable sales was already visible; nothing that links a held-out "
          "building to its siblings (the controls' contacts, the citywide name search, sibling registrations, other-borough "
          "sibling legals, deed parties) had been pulled. The deed records come from the Stage 1 ACRIS table (office 1, pulled "
          "for the cohort build) and the other-office table added by the correction; neither says which buildings are "
          "siblings (see the note at the end of `PREREGISTRATION.md`)." % (
              F["pairs_agent_only"], F["pairs"]), ""]

    L += sweep_md(d)

    gl = O["gap"]
    ho_, rf = O["hold_off"], O["refi_on"]
    L += ["### Correction: documents filed under other ACRIS recording offices (2026-12-14)", "",
          "ACRIS's `recorded_borough` is the recording office a document was filed under, not the borough of the property. "
          "The first run read every Manhattan building's deeds and mortgages from office 1 only. Most documents citywide carry "
          "office 1, but some Manhattan ones carry office 2, 3 or 4: %d of the %s Manhattan deeds of $1M+ with 2023-2026 "
          "document IDs (%s). Going the other way, most deeds on sibling buildings outside Manhattan carry office 1, and the "
          "first run had looked those up under offices 2-5 only. One request pulled every deed and mortgage of $1M+ filed under "
          "another office, with the same filters as the Stage 1 pull (%s documents), and every step that reads ACRIS history "
          "now uses all offices. No sample was redrawn, and no definition, window or threshold changed." % (
              O["mn_other"], "{:,}".format(O["mn_deeds"]), pct(O["mn_other"] / O["mn_deeds"]), "{:,}".format(O["n_docs"])), "",
          "- **The samples hold.** Checked against every office, %s of the %s controls (primary and held-out) had an "
          "arm's-length sale between 2024-07-01 and 2026-12-01, and %s. %d of the %s sampled buildings have at least one "
          "deed or mortgage filed under another office; those records are what moved the numbers below." % (
              "none" if O["ctrl_fail"] == 0 else O["ctrl_fail"], "{:,}".format(O["n_ctrl"]),
              "no eligible sale moves to an earlier sale date" if O["t0_moved"] == 0 else
              "%d eligible sales move to an earlier sale date" % O["t0_moved"], O["olots"], "{:,}".format(O["n_cohort"])),
          "- **The sale frame missed %s:** scope-eligible sales (C/D/S, $3M-$30M, recorded 2025-01-01 to 2026-10-31) filed "
          "under another office, against %d in the frame (%s of the total). They are in neither sample nor in "
          "`crm_handoff.csv`; `CRM_HANDOFF.md` lists them so they can be added by hand." % (
              plural(gl, "sale"), O["pool"], pct(gl / (gl + O["pool"]))),
          "- **What changed underneath:** long hold switched off where an earlier deed turned up (primary: %d sales, %d "
          "controls; held-out: %d sales, %d controls), and the refinancing wall changed where a mortgage turned up (primary: "
          "%s; held-out: %s). In the follow-up, %d more in-window sibling deeds were found (%d on siblings outside Manhattan "
          "filed under office 1, %d on Manhattan siblings filed under offices 3-4); the trigger switched on for %s and %s." % (
              ho_[0], ho_[1], ho_[2], ho_[3], onoff(rf[0], rf[1]), onoff(rf[2], rf[3]), O["fu_new"], O["fu_new_outer"],
              O["fu_new_mn"], plural(O["fu_on_sold"], "sale"), plural(O["fu_on_ctrl"], "control")),
          "- **Live list and CRM file:** %s that fired on the live scan had in fact sold since 2024-07-01 under another office "
          "and %s dropped (%s triggered lots remain; %s). In `crm_handoff.csv`, `refi_wall_4_10y` changed "
          "on %s and %s; `signal_A_fired` and every other signal column are unchanged." % (
              plural(O["live_gone"], "lot"), "is" if O["live_gone"] == 1 else "are", "{:,}".format(O["live_left"]),
              "none scored high enough for the top 30, which is unchanged" if O["live_top_ok"] else
              "some scored high enough for the top 30, so the list changed",
              plural(O["crm_hist"], "historical sale"), plural(O["crm_live"], "live row")), "",
          "| Sample | Trigger | As first reported (SOLD vs UNSOLD triggered, lift [95% CI], p) | Corrected | Verdict |",
          "|---|---|---|---|---|"]
    for _, row in d["ofix"].iterrows():
        L.append(ofix_row(row))
    L += [""]

    L += ["## Entity resolution and fee-manager audit", "",
          "- **Cohort build:** %s Manhattan `DEED` documents of $3M-$30M -> %d eligible C/D/K/O/S buildings after hygiene "
          "filters (funnel in `calibration.duckdb`, table `sold_hygiene_funnel`) -> %d C/D/S -> %d sampled with seed 42. "
          "Controls: %d buildings matched on building class and ZIP (%d at that level), inside the SOLD size band "
          "(%s-%s sq ft), with no arm's-length deed of $1M+ from 2024-07-01 to 2026-12-01, re-checked against each lot's full "
          "ACRIS history under every recording office (%s)." % (
              "{:,}".format(deeds), elig, pool, n_sold, n_unsold, int((d["features"].match_level == "bldgclass+zipcode").sum()),
              "{:,.0f}".format(lo_area), "{:,.0f}".format(hi_area), plural(int(d["ctrl_fail"]), "failure")),
          "- **Section-5 scope fallback applied:** HPD registration covers only %s of the eligible store (K) and office (O) "
          "buildings, so the primary cohort is C/D/S, where HPD registration is required (3+ residential units)." % pct(ko_cov),
          "- **HPD coverage:** %d of %d cohort buildings (%s) have an HPD registration." % (reg_total, n_sold + n_unsold, pct(reg_total / (n_sold + n_unsold))),
          "- **Point-in-time check on SOLD registrations:** HPD publishes only each building's current registration. Of %d "
          "registered SOLD buildings, %d now list the buyer as owner (owner name equals the ACRIS grantee) and %d more were "
          "re-registered after the sale. Only %d still show the seller, so Axis B1 is tested on those %d plus %d registered "
          "UNSOLD buildings. Using the buyer's portfolio would have leaked post-sale information." % (
              sold_reg, sold_buyer_name, sold_buyer_date, sold_valid, sold_valid, int(B1.n_unsold)),
          "- **Sponsor clusters:** %d distinct sponsor keys (HPD `HeadOfficer` person + business address, or `Agent` organization "
          "+ business address; HPD's data has no `ManagingAgent` type, the managing agent is the `Agent` contact) on %d "
          "linkage-valid buildings, %d building-key links in all. A citywide search of HPD contacts sized each key's cluster; "
          "the median non-mega cluster has %d buildings. %d linked cohort buildings (%d SOLD, %d UNSOLD) resolve to a "
          "multi-building sponsor." % (
              d["keys"][1], d["keys"][2], d["keys"][0], int(nonmega.n_buildings_key.median()), multi_bldg,
              int(sib.loc["SOLD", "with_sib"]), int(sib.loc["UNSOLD", "with_sib"])),
          "- **Fee-manager guardrail:** %d keys covering more than 50 buildings were quarantined in `high_cardinality_managers` "
          "and never used to link siblings (%d managing agents, %d head officers). Largest: %s." % (
              len(mega), int((mega.key_type == "Agent").sum()), int((mega.key_type == "HeadOfficer").sum()),
              "; ".join("%s (%d)" % (m.name.title(), m.n_buildings_key) for m in mega.head(5).itertuples())), ""]

    L += ["## Top 15 historical signal-triggered sales", "",
          "The strongest primary signal by lift is Axis A. These are the SOLD buildings where it fired, ranked by violation "
          "count inside [T0-545d, T0-180d]. Lead time = days from the first and last counted filing to the closing date (T0). "
          "\"Publicly credited to BKREA\" means the address appears on one of the %d bkrea.com pages fetched; it says nothing "
          "about whether BKREA knew of the deal." % len(pages), "",
          "| # | Address | BBL | Sale date | Price | Seller (ACRIS grantor) | Signals in window | Lead time (days) | Publicly credited to BKREA |",
          "|---|---|---|---|---|---|---|---|---|"]
    for _, x in spot.head(15).iterrows():
        sig = "%d HPD-C, %d ECB, %d hazardous" % (x.hpd_class_c_win, x.dob_ecb_count_win, x.dob_hazardous_count_win)
        note = (" (%s)" % x.transfer_notes) if isinstance(x.transfer_notes, str) and x.transfer_notes else ""
        L.append("| %d | %s | %s | %s | %s | %s%s | %s | %d-%d | %s |" % (
            x["rank"], esc(x.address).title(), x.bbl, pd.to_datetime(x.sale_date_t0).date(), money(x.price),
            esc(x.seller_acris_grantor), note, sig, x.lead_days_last_signal, x.lead_days_first_signal, x.publicly_credited_to_bkrea))
    L += ["", "Result: %d of %d publicly credited to BKREA; external broker attribution unverified. %d of the %d pages "
          "(all eight sales-record pages and the listings page) contain no deal addresses in their HTML because their deal "
          "lists load through third-party scripts, so only the press and success-stories pages could produce a match. The "
          "matcher does find BKREA's own 500 Columbus Avenue deal on %s, so a \"no\" here is a limit of public pages, not of "
          "the code. A \"no\" is never a missed lead: public data cannot tell apart a lead BKREA never saw, one it pitched and "
          "lost to another broker, and one it chose to pass on." % (n_yes, len(spot), no_addr_pages, len(pages), pos_ctrl), "",
          "The same check on all %d eligible sales (in `crm_handoff.csv`) finds %d publicly credited to BKREA: %s." % (
              n_hist, len(credited), "; ".join("%s, %s, %s (%s; signal_A %s)" % (
                  esc(x.address).title(), x.sale_date, money(float(x.sale_price)), x.bkrea_page_match,
                  "fired" if x.signal_A_fired == "yes" else "did not fire") for x in credited.itertuples()) or "none"), ""]

    L += ["## Top 10 live watchlist (December 2026) - Exploratory / Unvalidated", "",
          "**No primary trigger passed, so this list is not validated.** Per the pre-registered rule it ranks by the best "
          "non-failing trigger (Axis A) on filings dated 2025-12-14 to 2026-12-14, among Manhattan C/D/S buildings in the "
          "SOLD size band with no arm's-length deed since 2024-07-01 under any ACRIS recording office. One filter was added after pre-registration: lots that "
          "PLUTO lists as government or tax-exempt owned (owner type C, M, O or X) are left out as non-brokerage targets. Expect a flagged building to sell at roughly %s-%sx "
          "the base rate (held-out and in-sample lift), about %s a year against the spec's assumed 2%%. Full filing lists are "
          "in `live_watchlist.csv`; ranks 1-30 are in `crm_handoff.csv`." % (
              x2(R.loc["A", "lift"]), x2(A.lift), prob(A.p_sale_given_trigger)), "",
          "| # | BBL | Address | Owner (HPD / PLUTO) | HPD head officer / managing agent | Siblings | Filings in last 12 months | First / last filing | Notes |",
          "|---|---|---|---|---|---|---|---|---|"]
    for _, x in live.iterrows():
        owner = esc(x.owner_hpd) or esc(x.owner_pluto)
        spons = "%s / %s" % (esc(x.hpd_head_officer) or "n/a", esc(x.hpd_managing_agent) or "n/a")
        sibs = str(int(x.sibling_count_nonmega)) + (" (+ mega link)" if isinstance(x.mega_manager_links, str) and x.mega_manager_links else "")
        fil = "%d HPD-C, %d ECB, %d hazardous" % (x.hpd_class_c_win, x.dob_ecb_count_win, x.dob_hazardous_count_win)
        L.append("| %d | %s | %s | %s | %s | %s | %s | %s / %s | %s |" % (
            x["rank"], x.bbl, esc(x.address).title(), owner, spons, sibs, fil, x.first_filing, x.last_filing, esc(x["flags"])))
    L += [""]

    n_flag = int((hist.signal_A_fired == "yes").sum())
    n_live = int((crm.row_type == "live_watchlist").sum())
    L += ["## Day 1 internal CRM calibration spec", "",
          "Public data can say whether a flagged building sold. Only a brokerage's own records can say what the brokerage knew. "
          "The handoff file `crm_handoff.csv` (dictionary: `CRM_HANDOFF.md`) is built so BKREA can do this with its own CRM "
          "and tools, without this repo: all %d eligible sales in the frame (%d flagged by Axis A, %d not) plus the %d "
          "live-watchlist buildings, public-record columns filled, CRM columns blank; `CRM_HANDOFF.md` lists %s filed under "
          "another ACRIS recording office that the frame missed. Nothing here is computed from the blank columns." % (
              n_hist, n_flag, n_hist - n_flag, n_live, plural(len(d["ogap"]), "more sale")), "",
          "1. **Join on BBL, not names.** Each row carries the 10-digit BBL; owner names (ACRIS grantor and grantee, HPD owner, "
          "head officer and managing agent) are a secondary, confirm-by-hand match.",
          "2. **Split every sale three ways; this is the core.** For each sale BKREA did not handle, record whether it (a) never "
          "saw the opportunity, (b) pitched and lost (and to whom), or (c) knew and chose to pass (and why). Public pages cannot "
          "separate these; the `outcome`, `lost_to` and `pass_reason` columns can. Fill the unflagged rows too: they are the "
          "comparison group.",
          "3. **Measure the head start.** `date_first_aware` minus `signal_date`: negative means BKREA already knew, positive is "
          "how far ahead the public filing was.",
          "4. **Re-test the signal on BKREA's own outcome.** Same statistics and thresholds as the kill-test: do flagged sales "
          "differ from unflagged ones in whether BKREA knew in time, pitched or won? Decide on the `primary` rows and confirm "
          "on the `holdout` rows, as here. Once `outcome` is filled, BKREA's miss rate among flagged sales is a count, not "
          "an estimate.",
          "5. **Close the data gaps going forward.** Snapshot HPD registrations monthly so sponsor links can be read as of any "
          "past date (the gap that sank Axis B1 here), log contacts and outcomes on the live rows, and keep the verification "
          "gate in front of every list. The same file layout works for BKREA in New York and for BR Advisors / NPCG in Boston, "
          "though Boston's deed, assessment and violation data were not checked for this build.", ""]

    L += ["## Gaps, methodological caveats and sources", "",
          "- **Axis B1 is biased against itself.** Sellers that liquidated several buildings have fewer buildings left on file, "
          "and sold siblings are now registered to their buyers. Linked SOLD buildings average %.1f siblings versus %.1f for "
          "UNSOLD; among those with at least one sibling, B1 fired for %d of %d SOLD and %d of %d UNSOLD. A deed on a "
          "still-registered sibling is mostly the current registrant buying, not selling (on held-out data, %d of %d in-window "
          "sibling deeds). Read the B1 FAIL as \"not testable with current-only HPD data\", not as proof that sponsor distress "
          "is irrelevant." % (
              sib.loc["SOLD", "avg_sib"], sib.loc["UNSOLD", "avg_sib"], int(sib.loc["SOLD", "b1_with_sib"]), int(sib.loc["SOLD", "with_sib"]),
              int(sib.loc["UNSOLD", "b1_with_sib"]), int(sib.loc["UNSOLD", "with_sib"]), F["bought"], F["n_deeds"]),
          "- **Some triggers could never pass.** The maximum possible lift is 1 / UNSOLD rate: %sx for B1 and %sx for B2, both "
          "under 2.5x. Long hold fires for most buildings because ACRIS deeds of $1M+ are searched only back to 2009 (a building "
          "with none counts as long-held). Definitions came from the spec, except the 15-year long-hold cut-off, which was "
          "set at pre-registration; none was changed after seeing results. The post-hoc sweep (Addendum B) tries other cut "
          "points and changes no verdict." % (
              x2(B1.max_attainable_lift), x2(B2.max_attainable_lift)),
          "- **Case-control assumptions.** The 2% annual turnover base rate is the spec's assumption, not measured here. Odds "
          "ratios approximate relative risk because sales are rare. Four primary tests: Holm-adjusted p-values are shown; "
          "exploratory rows are labeled and were checked on held-out data.",
          "- **Sample notes.** All 150 SOLD T0s use the deed's document date (median 11 days before recording). SOLD includes "
          "a few non-brokered transfers that pass the deed filter (a referee's foreclosure deed, a transfer to Fannie Mae and an "
          "HDFC recapitalization appear among the top 20). PLUTO 26v3 attributes are current, so a SOLD building's class and "
          "owner type reflect the buyer; owner type X (exempt) appears on %d SOLD and %d UNSOLD buildings, type C on %d UNSOLD." % (
              otn("SOLD", "X"), otn("UNSOLD", "X"), otn("UNSOLD", "C")),
          "- **Held-out set is not fully independent.** %d held-out buildings were conveyed on the same multi-lot deed as one of "
          "%d primary-sample buildings (%d deeds), so the two samples share some transactions." % d["shared_deeds"],
          "- **Data currency.** ACRIS data are good through 2026-11-30, so deeds recorded after that are not in either cohort. "
          "Manhattan legals were mapped by document-ID range (IDs begin with their creation date); 5 of 49,175 Manhattan deeds "
          "recorded since July 2023 have pre-2023 IDs and could be missed there, which is why controls were re-checked against "
          "each lot's full history.",
          "- **No cushion on broker capture.** A bound on a firm's true miss rate among flagged sales (somewhere between zero and "
          "every sale not publicly credited) is only a theoretical idea. It cannot be computed until CRM records define its "
          "inputs, so no such number appears here. `CRM_HANDOFF.md` lists the columns that would make it a direct count.",
          "- **Budget.** %d of the 300 allowed HTTP requests were used (ledger: `logs/http_ledger.tsv`, including 2 manual "
          "reachability checks and 2 diagnostic counts of ACRIS documents by recording office; a few early responses that the "
          "corrected pipeline no longer reads stay cached as an audit trail, see `README.md`). `python3 run_calibration.py replay` rebuilds everything from the cached responses with zero "
          "network calls. The 13 bkrea.com pages are third-party content and are not committed to the repo (their SHA-256 "
          "hashes are in `data/raw/index.tsv`); on a fresh clone, `python3 run_calibration.py live` fetches them once." % d["ledger"], ""]
    L += ["**Sources** (NYC Open Data, Socrata SODA API; Last-Modified header at pull time):", ""]
    for key, o in d["schema"].items():
        L.append("- %s: `%s` (Last-Modified %s)" % (o["title"], o["endpoint"], o["last_modified"]))
    L.append("- ACRIS Document Control Codes: `https://data.cityofnewyork.us/resource/7isb-wh4c.json` (doc-type classes)")
    L.append("- bkrea.com public pages (fetched 2026-12-14): " + ", ".join("`%s`" % u for u in pages.url))
    L += ["", "## Verification gate output (`python3 verify_calibration.py`)", "", VERIFY_START, "```", "(verification not yet run)",
          "```", VERIFY_END, ""]
    return "\n".join(L)


# ---------------------------------------------------------------- CRM handoff data dictionary
def crm_md(d):
    crm, stats = d["crm"], d["stats"].set_index("trigger_id")
    rep = d["repl"].set_index("trigger_id")
    hist = crm[crm.row_type == "historical_sale"]
    live = crm[crm.row_type == "live_watchlist"]
    n_flag = int((hist.signal_A_fired == "yes").sum())
    credited = hist[hist.publicly_credited_to_bkrea == "yes"]
    refl = hist.hpd_registration_reflects
    n_buyer_name = int(refl.str.startswith("BUYER").sum())
    n_buyer_date = int(refl.str.startswith("LIKELY BUYER").sum())
    A = stats.loc["A"]
    p_trig = float(A.p_sale_given_trigger)
    gap, O = d["ogap"], office_facts(d)
    L = ["# CRM handoff: public-record signal file for a brokerage CRM", "",
         "**File:** `crm_handoff.csv`: %d rows x %d columns, UTF-8, comma-separated, one header row. Built 2026-12-14 from NYC "
         "public records and public bkrea.com pages only. It holds no BKREA data, and nothing in this repo is computed from the "
         "blank CRM columns." % (
             len(crm), len(crm.columns)), "",
         "**Why it exists.** Public records show which buildings sold and which had distress filings first. They cannot show "
         "what a brokerage knew. Whether a sale BKREA did not handle was (1) never on its radar, (2) pitched and lost, or (3) "
         "passed on by choice is only in BKREA's own records. This file lines up each sale with its public signals so those "
         "three cases can be counted in any CRM, spreadsheet or AI tool, without this repo.", "",
         "## Rows", "",
         "| `row_type` | Rows | What they are |", "|---|---|---|",
         "| `historical_sale` | %d | Every Manhattan multifamily or mixed-use (building class C, D, S) sale of $3M-$30M recorded "
         "2025-01-01 to 2026-10-31 that passed the hygiene filters, one row per building, flagged or not (%s filed under "
         "another ACRIS recording office are listed under *Known gap* instead). %d have `signal_A_fired` = yes; the other %d "
         "are the comparison group. %d were the kill-test sample and %d the held-out check (`analysis_sample` = primary / "
         "holdout). |" % (len(hist), plural(len(gap), "more sale"), n_flag, len(hist) - n_flag,
                          int((hist.analysis_sample == "primary").sum()), int((hist.analysis_sample == "holdout").sum())),
         "| `live_watchlist` | %d | Unsold buildings ranked by building-distress filings in the 12 months to 2026-12-14. "
         "**Exploratory / Unvalidated:** the signal did not pass the kill-test. |" % len(live), "",
         "Historical rows are sorted by sale date, newest first, flagged and unflagged together; live rows follow by rank.", "",
         "## How to join", "",
         "- **Key: `bbl`**, 10 digits: borough (1 = Manhattan), 5-digit block, 4-digit lot; also split into `borough_code`, "
         "`block`, `lot`. Each BBL appears once. Keep it as text. If the CRM stores addresses only, convert them to BBL first "
         "(NYC GeoSearch or PLUTO) rather than matching address strings.",
         "- **Owners are a secondary match.** `seller_acris`, `buyer_acris`, `hpd_owner`, `hpd_head_officer` and "
         "`hpd_managing_agent` are names as recorded, spelling variants included. Treat a name match as a candidate to confirm.",
         "- `tax_lots_on_deed` above 1 means one deed, and one price, covered several lots.", "",
         "## Pre-filled columns (public records)", "",
         "| Column | Meaning |", "|---|---|",
         "| `row_type`, `bbl`, `borough_code`, `block`, `lot` | Row kind and tax-lot key |",
         "| `address`, `zipcode`, `bldgclass`, `bldgarea_sqft`, `residential_units`, `year_built` | PLUTO 26v3 attributes (current) |",
         "| `current_owner_pluto` | PLUTO's current owner; for a sold building this is usually the buyer |",
         "| `analysis_sample` | primary (the 150-sale kill-test sample) or holdout (the %d-sale replication); blank on live rows |" % int((hist.analysis_sample == "holdout").sum()),
         "| `sale_date`, `sale_date_source` | Deed document date (the analysis date, T0); recorded date if the document date was invalid |",
         "| `recorded_date`, `sale_price`, `acris_document_id` | ACRIS recording date, deed amount and document ID |",
         "| `tax_lots_on_deed` | Whole tax lots conveyed by the same deed |",
         "| `seller_acris`, `buyer_acris` | ACRIS grantor and grantee names; several parties are separated by \" \\| \" |",
         "| `transfer_notes` | Referee's (foreclosure) deed, Fannie Mae / Freddie Mac party, HDFC party, or multi-lot deed |",
         "| `signal_A_fired` | yes / no. Building distress: at least 1 hazardous filing (ECB Class 1 or stop-work; DOB IMEGNCY, "
         "EGNCY, UB, COMPBLD, FISPHAZ) or at least 3 violations in total (DOB ECB of any class + DOB hazardous + HPD Class C) "
         "inside the window |",
         "| `signal_window_start`, `signal_window_end` | Historical rows: sale date minus 545 days to sale date minus 180 days, so "
         "filings in the last 180 days before a sale are deliberately not counted. Live rows: 2025-12-14 to 2026-12-14 |",
         "| `signal_date` | Date of the filing that first made `signal_A_fired` true, counting from the window start; blank if it never fired |",
         "| `days_signal_to_sale` | `sale_date` minus `signal_date`, in days |",
         "| `first_filing_in_window`, `last_filing_in_window` | First and last counted filing, fired or not |",
         "| `hpd_class_c_in_window`, `dob_ecb_in_window`, `dob_hazardous_in_window` | Counts of HPD Class C violations, DOB ECB "
         "violations and hazardous filings in the window |",
         "| `signal_evidence` | Every counted filing: date, source, class or type, and record ID (ECB violation number; DOB "
         "Violations record `isn_dob_bis_viol`; HPD building ID) |",
         "| `refi_wall_4_10y`, `last_financing_date`, `financing_age_years_at_window_end` | Exploratory, not a tested signal: the "
         "last ACRIS mortgage, consolidation or extension of $1M+ on or before the window end, and whether it was 4-10 years old |",
         "| `hpd_owner`, `hpd_head_officer`, `hpd_managing_agent` | From the building's current HPD registration (the managing "
         "agent is HPD contact type `Agent`) |",
         "| `hpd_registration_reflects` | Whose registration that is. HPD keeps only the current one: for %d of the %d sold "
         "buildings the owner name already matches the buyer, and %d more were re-registered after the sale |" % (
             n_buyer_name, len(hist), n_buyer_date),
         "| `hpd_registration_ids` | HPD registration IDs |",
         "| `live_rank`, `live_label`, `live_notes` | Live rows: rank, \"Exploratory / Unvalidated\", and flags such as HDFC co-op "
         "or a lender-named owner |",
         "| `publicly_credited_to_bkrea`, `bkrea_page_match` | Historical rows: yes if the address appears on one of the 13 public "
         "bkrea.com pages fetched 2026-12-14, with the page. Most sales-record pages load their deal lists through a "
         "third-party script and expose no addresses, so a \"no\" is not a missed lead. %d yes: %s |" % (
             len(credited), "; ".join("%s (%s, signal_A %s)" % (esc(x.address).title(), x.bkrea_page_match,
                                                                 "fired" if x.signal_A_fired == "yes" else "did not fire")
                                     for x in credited.itertuples()) or "none"), "",
         "## Columns for BKREA to fill (left blank)", "",
         "| Column | Fill with | Values |", "|---|---|---|",
         "| `crm_property_id` | Your CRM's ID for the building, for re-joining | any |",
         "| `crm_first_record_date` | First date the building or its owner appears in your CRM | YYYY-MM-DD; blank if not in the CRM before the sale (historical) or not in it now (live) |",
         "| `date_first_aware` | First date you knew this owner might sell (call note, owner inquiry, market talk) | YYYY-MM-DD; blank if not before the sale (historical) or not yet (live) |",
         "| `owner_contacted` | Logged outreach to the owner about this building, before the sale (historical) or to date (live) | yes / no |",
         "| `first_owner_contact_date` | Date of that first outreach | YYYY-MM-DD |",
         "| `pitched` | You delivered a BOV, proposal or listing pitch | yes / no |",
         "| `pitch_date` | Date of the first pitch | YYYY-MM-DD |",
         "| `outcome` | What happened (definitions below) | historical: won, lost, passed, never_aware, unknown. Live: open, then won, lost or passed |",
         "| `lost_to` | Broker that got the assignment, or \"direct\" if none | text; only when `outcome` = lost |",
         "| `pass_reason` | Why you chose not to pursue it | text; only when `outcome` = passed |",
         "| `crm_notes` | Anything else | text |", "",
         "`outcome` values: **won**, BKREA brokered the sale. **lost**, BKREA pursued the assignment (contacted the owner about "
         "selling, or pitched) and the owner used another broker or sold directly. **passed**, BKREA knew of the opportunity "
         "before the sale and chose not to pursue it. **never_aware**, BKREA did not know of the opportunity before the sale "
         "closed, even if the building was in its database. **unknown**, the records do not say.", "",
         "Fill every historical row, flagged or not: the unflagged rows are the comparison group, and the calculations below "
         "mean nothing without them. Do not drop or reorder rows.", "",
         "## What the filled columns make possible (method only; nothing is computed here)", "",
         "1. **The three-way split.** Count the flagged historical sales by `outcome`: never_aware (never saw it), lost (pitched "
         "and lost, with `lost_to`), passed (chose to pass, with `pass_reason`), plus won. Repeat for the unflagged sales as "
         "the baseline.",
         "2. **Was it already in the CRM?** The share of flagged sales with `crm_first_record_date` before `signal_date` shows "
         "whether the signal would have added buildings to BKREA's database or only re-flagged ones it already tracks.",
         "3. **Head start.** For flagged sales, `date_first_aware` minus `signal_date` in days. Positive values are how far "
         "ahead the public filing was; negative values mean BKREA already knew.",
         "4. **Do flags point to deals BKREA did not already see?** A 2x2 table: flagged or not, against aware by "
         "`signal_window_end` (`date_first_aware` on or before it) or not. Use the kill-test's statistics (lift, odds ratio, "
         "two-sided Fisher exact test); set the rule on the `primary` rows and confirm it on the `holdout` rows.",
         "5. **Capture and win rate.** Won as a share of all sales, and won / (won + lost) when pitched, flagged against unflagged.",
         "6. **Miss rate among flagged sales becomes a count:** never_aware / flagged sales. From public data alone it could be "
         "anything from none to every flagged sale not publicly credited to BKREA, which is too wide to use; that is why the "
         "brief computes no bound or cushion. With `outcome` filled, no bound is needed.",
         "7. **Live rows are a forward log, not a test.** Record contacts, pitches and outcomes as they happen. At the brief's "
         "estimate of about %s a year for a flagged building (which assumes a 2%% base rate), %d buildings imply roughly %.1f "
         "expected sales a year, far too few to confirm or reject the signal." % (prob(p_trig), len(live), len(live) * p_trig), "",
         "## Known gap: sales filed under another ACRIS recording office", "",
         "ACRIS's `recorded_borough` is the recording office a document was filed under, not the property's borough. The sale "
         "frame behind this file read office 1 only, so these %s, which pass the same filters (C/D/S, $3M-$30M, recorded "
         "2025-01-01 to 2026-10-31, whole-lot deed, PLUTO hygiene) but were filed under another office, are not in it. They "
         "were found after the file was built (2026-12-14). Add them by hand if the CRM tracks them; their signal columns were "
         "not computed." % plural(len(gap), "sale"), "",
         "| BBL | Address | Sale date (T0) | Recorded | Price | ACRIS document ID | Office |", "|---|---|---|---|---|---|---|"] + [
         "| %s | %s | %s | %s | %s | %s | %s |" % (x.bbl, esc(x.address).title(), pd.to_datetime(x.t0).date(), pd.to_datetime(x.rec_date).date(),
                                                money(float(x.document_amt)), x.document_id, x.recorded_office) for x in gap.itertuples()] + [
         "", "## Limits", "",
         "- Public records only. Filings and sales are facts; whether BKREA knew is not, and nothing here guesses it.",
         "- ACRIS history here reads every recording office (corrected 2026-12-14: `refi_wall_4_10y` changed on %s and %s; "
         "`signal_A_fired` and the other signal columns did not change)." % (plural(O["crm_hist"], "historical row"),
                                                                           plural(O["crm_live"], "live row")),
         "- `signal_A_fired` was WEAK / MIXED in the kill-test: lift %sx in-sample (p = %s), %sx held out (p = %s). It is a "
         "modest association, not a validated lead score." % (x2(A.lift), p4(A.fisher_p), x2(rep.loc["A", "lift"]), p4(rep.loc["A", "fisher_p"])),
         "- HPD contacts are current only, and PLUTO attributes are current (26v3). ACRIS data run through 2026-11-30.",
         "- Full method, statistics and sources: `CALIBRATION_BRIEF.md`.", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- HTML report
CSS = """
.viz-root{color-scheme:light;--page:#f9f9f9;--surface-1:#ffffff;--text-primary:#191919;--text-secondary:#666666;
--grid:#e7e7e7;--axis:#c2c2c2;--border:rgba(11,11,11,0.10);--series-1:#257de0;--series-2:#f47230;
--good:#0aac23;--warning:#fbb315;--critical:#dc3c3d;--chip-ink:#ffffff;--chip-ink-warn:#0b0b0b}
@media (prefers-color-scheme: dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;--page:#0b0b0b;
--surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;
--border:rgba(255,255,255,0.10);--series-1:#338ced;--series-2:#e76624}}
:root[data-theme="dark"] .viz-root{color-scheme:dark;--page:#0b0b0b;--surface-1:#191919;--text-primary:#efefef;
--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;--border:rgba(255,255,255,0.10);--series-1:#338ced;--series-2:#e76624}
*{box-sizing:border-box}
body{margin:0}
.viz-root{background:var(--page);color:var(--text-primary);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;padding:24px;min-height:100vh}
.wrap{max-width:1180px;margin:0 auto}
h1{font-size:22px;margin:0 0 4px}
h2{font-size:17px;margin:28px 0 10px}
.sub{color:var(--text-secondary);margin:0 0 16px}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:16px;margin:12px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}
.tile{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:14px}
.tile .label{color:var(--text-secondary);font-size:13px}
.tile .value{font-size:28px;font-weight:600;margin:4px 0}
.chip{display:inline-flex;align-items:center;gap:6px;border-radius:999px;padding:2px 10px;font-weight:600;font-size:12px}
.chip.pass{background:var(--good);color:var(--chip-ink)} .chip.weak{background:var(--warning);color:var(--chip-ink-warn)}
.chip.fail{background:var(--critical);color:var(--chip-ink)} .chip.expl{background:var(--grid);color:var(--text-primary)}
table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid);vertical-align:top}
th{color:var(--text-secondary);font-weight:600}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto}
.legend{display:flex;gap:18px;color:var(--text-secondary);font-size:12.5px;margin:4px 0 8px}
.legend span{display:inline-flex;align-items:center;gap:6px}
svg text{fill:var(--text-secondary);font-size:11.5px}
svg .rowlabel{fill:var(--text-primary)}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);color:var(--text-primary);border:1px solid var(--border);
border-radius:8px;padding:8px 10px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.15);display:none;max-width:300px}
#tip b{font-size:14px}
.meter{height:10px;border-radius:999px;background:#cce3fd;overflow:hidden}
.meter > div{height:100%;background:#257de0;border-radius:999px}
.note{color:var(--text-secondary);font-size:12.5px}
.mark:focus{outline:2px solid var(--text-primary);outline-offset:2px}
"""

JS = """
(function(){
  var tip=document.getElementById('tip');
  function show(e,el){
    var d=JSON.parse(el.getAttribute('data-tip'));
    while(tip.firstChild){tip.removeChild(tip.firstChild);}
    var b=document.createElement('b'); b.textContent=d.v; tip.appendChild(b);
    d.rows.forEach(function(r){var div=document.createElement('div'); div.textContent=r; tip.appendChild(div);});
    tip.style.display='block';
    var x=(e.clientX||el.getBoundingClientRect().left)+14, y=(e.clientY||el.getBoundingClientRect().top)+14;
    tip.style.left=Math.min(x, window.innerWidth-320)+'px'; tip.style.top=y+'px';
  }
  document.querySelectorAll('[data-tip]').forEach(function(el){
    el.addEventListener('pointermove',function(e){show(e,el);});
    el.addEventListener('focus',function(e){show(e,el);});
    el.addEventListener('pointerleave',function(){tip.style.display='none';});
    el.addEventListener('blur',function(){tip.style.display='none';});
  });
})();
"""


def chip(verdict):
    v = str(verdict)
    if v.startswith("PASS"):
        return '<span class="chip pass">&#10003; PASS</span>'
    if v.startswith("WEAK"):
        return '<span class="chip weak">! WEAK / MIXED</span>'
    if v.startswith("FAIL"):
        return '<span class="chip fail">&#10005; FAIL (KILL)</span>'
    return '<span class="chip expl">exploratory</span>'


def forest_svg(stats, repl):
    import math
    rows = []
    for _, r in stats.iterrows():
        rr = repl[repl.trigger_id == r.trigger_id]
        rows.append((r, rr.iloc[0] if len(rr) else None))
    W, left, right, top, rowh = 1100, 360, 40, 56, 30
    H = top + rowh * len(rows) + 40
    lo, hi = 0.1, 8.0
    def X(v):
        v = min(max(v, lo), hi)
        return left + (math.log(v) - math.log(lo)) / (math.log(hi) - math.log(lo)) * (W - left - right)
    out = ['<svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="Relative lift with 95%% confidence intervals, '
           'in-sample and held-out, on a log scale">' % (W, H)]
    for t in [0.1, 0.25, 0.5, 1, 2, 4, 8]:
        out.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="var(--grid)" stroke-width="1"/>' % (X(t), X(t), top - 8, H - 30))
        out.append('<text x="%.1f" y="%d" text-anchor="middle">%sx</text>' % (X(t), H - 14, ("%g" % t)))
    for v, name, anchor, dx, dy in [(1.0, "no effect 1.0x", "end", -4, 18), (1.5, "kill line 1.5x", "start", 4, 36),
                                     (2.5, "pass bar 2.5x", "start", 4, 18)]:
        out.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="var(--text-secondary)" stroke-width="1.5" stroke-dasharray="6 4"/>' % (X(v), X(v), top - dy - 4, H - 30))
        out.append('<text x="%.1f" y="%d" text-anchor="%s">%s</text>' % (X(v) + dx, top - dy, anchor, name))
    for i, (r, rr) in enumerate(rows):
        y = top + rowh * i + rowh / 2
        label = ("%s%s" % ("" if r.tier == "primary" else "  ", r.trigger))[:64]
        weight = ' font-weight="600"' if r.tier == "primary" else ""
        out.append('<text class="rowlabel" x="%d" y="%.1f" dominant-baseline="middle"%s>%s</text>' % (8, y, weight, html.escape(label)))
        series = [(r, "var(--series-1)", "in-sample", -5, "circle")]
        if rr is not None:
            series.append((rr, "var(--series-2)", "held-out", 5, "diamond"))
        for s, color, nm, dy, shape in series:
            yy = y + dy
            tipd = {"v": "%sx lift (%s)" % (x2(s.lift), nm),
                    "rows": [str(r.trigger), "95%% CI %s-%s" % (x2(s.lift_ci_lo), x2(s.lift_ci_hi)),
                             "SOLD %s vs UNSOLD %s" % (pct(s.sold_rate), pct(s.unsold_rate)), "Fisher p %s" % p4(s.fisher_p),
                             "n = %d SOLD / %d UNSOLD" % (s.n_sold, s.n_unsold)]}
            out.append('<g class="mark" tabindex="0" data-tip="%s">' % html.escape(json.dumps(tipd), quote=True))
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="14" fill="transparent"/>' % (
                X(s.lift_ci_lo) - 6, yy - 7, X(s.lift_ci_hi) - X(s.lift_ci_lo) + 12))
            out.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" stroke="%s" stroke-width="2" stroke-linecap="round"/>' % (
                X(s.lift_ci_lo), X(s.lift_ci_hi), yy, yy, color))
            cx = X(s.lift)
            if shape == "circle":
                out.append('<circle cx="%.1f" cy="%.1f" r="5" fill="%s" stroke="var(--surface-1)" stroke-width="2"/>' % (cx, yy, color))
            else:
                out.append('<path d="M%.1f %.1fl6 6l-6 6l-6 -6z" fill="%s" stroke="var(--surface-1)" stroke-width="2"/>' % (cx, yy - 6, color))
            out.append("</g>")
    out.append("</svg>")
    return "\n".join(out)


def table_html(df, cols, num=()):
    h = ['<div class="scroll"><table><thead><tr>']
    h += ['<th class="%s">%s</th>' % ("num" if c in num else "", html.escape(lbl)) for c, lbl in cols]
    h.append("</tr></thead><tbody>")
    for _, r in df.iterrows():
        h.append("<tr>")
        for c, _ in cols:
            if c == "__verdict":
                cell = chip(r["verdict"])
            else:
                cell = html.escape(esc(r[c]))
            h.append('<td class="%s">%s</td>' % ("num" if c in num else "", cell))
        h.append("</tr>")
    h.append("</tbody></table></div>")
    return "".join(h)


def fu_html(d):
    """Post-hoc follow-up card: same numbers as the brief's follow-up section."""
    F = fu_facts(d)
    rows = []
    for tid in ("H_S", "H_S_sponsor_sold"):
        x = F["H"] if tid == "H_S" else F["HS"]
        a, b, c, dd = int(x.a_sold_trig), int(x.b_sold_not), int(x.c_unsold_trig), int(x.d_unsold_not)
        counts_only = str(x.verdict).startswith("COUNTS ONLY")
        rows.append({"trigger": x.trigger, "sold": "%s (%d/%d)" % (pct(a / (a + b)), a, a + b),
                     "unsold": "%s (%d/%d)" % (pct(c / (c + dd)), c, c + dd),
                     "lift": "n/a" if counts_only else "%sx [%s, %s]" % (x2(x.lift), x2(x.lift_ci_lo), x2(x.lift_ci_hi)),
                     "or": "n/a" if counts_only else "%s [%s, %s]" % (x2(x.odds_ratio), x2(x.or_ci_lo), x2(x.or_ci_hi)),
                     "p": "n/a" if counts_only else p4(x.fisher_p), "decision": x.verdict})
    sides = pd.DataFrame([{"side": "Sponsor bought the sibling", "n": F["bought"]},
                          {"side": "Sponsor sold the sibling", "n": F["sold"]},
                          {"side": "Unclear (names do not match either side)", "n": F["unclear"]}])
    H = F["H"]
    return "".join([
        "<h2>Post-hoc follow-up (held-out only): does a sibling sale predict fewer sales?</h2><div class=\"card\">",
        "<p><b>Labeled post-hoc; the Axis B1 verdict is unchanged.</b> Hypothesis (pre-registered in Addendum A before the data "
        "that decides it was pulled): a sponsor that recently sold another building is <i>less</i> likely to sell this one (lift &lt; 1). "
        "Tested on the %d of %d held-out sales and %d of %d controls that could be linked to a sponsor. "
        "Result: <span class=\"chip expl\">%s</span> %sx, p %s; the opposite direction and not significant.</p>" % (
            F["val_sold"], F["n_sold"], F["val_ctrl"], F["n_ctrl"], html.escape(str(H.verdict)), x2(H.lift), p4(H.fisher_p)),
        table_html(pd.DataFrame(rows), [("trigger", "Test (held-out, linked buildings)"), ("sold", "SOLD rate"), ("unsold", "UNSOLD rate"),
                                        ("lift", "Lift [95% CI]"), ("or", "Odds ratio [95% CI]"), ("p", "Fisher p"),
                                        ("decision", "Pre-registered decision")], num=("p",)),
        "<p class=\"note\">Decision rule fixed in advance: SUPPORTED needs lift &le; 0.40 and p &lt; 0.05; lift &lt; 1 with "
        "p &lt; 0.05 is DIRECTION CONFIRMED, WEAK; fewer than 10 linked sales or triggered buildings is NOT TESTABLE.</p>",
        "<p>The %d in-window sibling deeds, by the sponsor's side (ACRIS grantor / grantee names against the sibling's current "
        "HPD owner):</p>" % F["n_deeds"],
        table_html(sides, [("side", "Sponsor's side of the deed"), ("n", "Deeds")], num=("n",)),
        "<p class=\"note\">HPD keeps only each building's current registration: only %d of %d held-out sales could be linked, "
        "and a sibling the sponsor sold usually drops out of the sponsor's cluster once its buyer re-registers it, so the "
        "sibling sales this test can see are mostly purchases.</p></div>" % (F["val_sold"], F["n_sold"])])


def office_html(d):
    """Recording-office correction card: the same rows as the brief's correction table."""
    O = office_facts(d)
    fx = d["ofix"].copy()
    fx["sample_f"] = fx["sample"].map(OFIX_SAMPLE)
    fx["before_f"] = [ofix_side(r, "before") for _, r in fx.iterrows()]
    fx["after_f"] = [ofix_side(r, "after") if r["changed"] else "unchanged" for _, r in fx.iterrows()]
    fx["verdict_f"] = [("%s (unchanged)" % ofix_verdict(r["verdict_after"])) if not r["verdict_changed"] else
                       "%s \u2192 %s" % (ofix_verdict(r["verdict_before"]), ofix_verdict(r["verdict_after"])) for _, r in fx.iterrows()]
    return "".join([
        "<h2>Correction: documents filed under other ACRIS recording offices</h2><div class=\"card\">",
        "<p>ACRIS's <code>recorded_borough</code> is the recording office, not the property's borough. The first run read "
        "Manhattan buildings' deeds and mortgages from office 1 only, yet %d of the %s Manhattan deeds of $1M+ with 2023-2026 "
        "document IDs carry another office. One request added every office (%s documents) and the pipeline was re-run "
        "unchanged otherwise: %s.</p>" % (O["mn_other"], "{:,}".format(O["mn_deeds"]), "{:,}".format(O["n_docs"]),
                                         html.escape(office_verdict_text(O))),
        table_html(fx, [("sample_f", "Sample"), ("trigger", "Trigger"), ("before_f", "As first reported"),
                        ("after_f", "Corrected"), ("verdict_f", "Verdict")]),
        "<p class=\"note\">Cells read SOLD triggered / SOLD vs UNSOLD triggered / UNSOLD, then lift [95%% CI] and Fisher p. No "
        "sample was redrawn and no definition changed. The sale frame missed %s filed under another office; "
        "CRM_HANDOFF.md lists them.</p></div>" % plural(O["gap"], "scope-eligible sale")])


def report_html(d):
    s, r = d["stats"].copy(), d["repl"].copy()
    P = s[s.tier == "primary"]
    tiles = []
    for _, x in P.iterrows():
        tiles.append('<div class="tile"><div class="label">%s</div><div class="value">%sx</div>%s'
                     '<div class="note">SOLD %s vs UNSOLD %s · p %s · OR %s</div></div>' % (
                         html.escape(x.trigger), x2(x.lift), chip(x.verdict), pct(x.sold_rate), pct(x.unsold_rate),
                         p4(x.fisher_p), x2(x.odds_ratio)))
    for col, f in [("sold_rate", pct), ("unsold_rate", pct), ("fisher_p", p4), ("p_sale_given_trigger", prob)]:
        s[col + "_f"] = s[col].map(f)
        if col in r:
            r[col + "_f"] = r[col].map(f)
    s["lift_f"] = s.apply(lambda x: "%sx [%s, %s]" % (x2(x.lift), x2(x.lift_ci_lo), x2(x.lift_ci_hi)), axis=1)
    s["or_f"] = s.apply(lambda x: "%s [%s, %s]" % (x2(x.odds_ratio), x2(x.or_ci_lo), x2(x.or_ci_hi)), axis=1)
    s["holm_f"] = s["holm_p"].map(lambda v: "n/a" if pd.isna(v) else p4(v))
    s["pop_f"] = s.apply(lambda x: "%s %d / %d" % ("all" if x.population == "P_all" else "linked", x.n_sold, x.n_unsold), axis=1)
    r["lift_f"] = r.apply(lambda x: "%sx [%s, %s]" % (x2(x.lift), x2(x.lift_ci_lo), x2(x.lift_ci_hi)), axis=1)
    r["in_f"] = r["in_sample_lift"].map(lambda v: "%sx" % x2(v))
    r["dir_f"] = r["direction_replicates"].map(lambda v: "yes" if v else "no")
    spot, live, runs = d["spot"].copy(), d["live"].copy(), d["runs"].copy()
    spot["price_f"] = spot["price"].map(money)
    spot["sale_date_t0"] = pd.to_datetime(spot["sale_date_t0"]).dt.strftime("%Y-%m-%d")
    spot["lead_f"] = spot.apply(lambda x: "%d-%d" % (x.lead_days_last_signal, x.lead_days_first_signal), axis=1)
    spot["sig_f"] = spot.apply(lambda x: "%d HPD-C, %d ECB, %d hazardous" % (x.hpd_class_c_win, x.dob_ecb_count_win, x.dob_hazardous_count_win), axis=1)
    live["fil_f"] = live.apply(lambda x: "%d HPD-C, %d ECB, %d hazardous" % (x.hpd_class_c_win, x.dob_ecb_count_win, x.dob_hazardous_count_win), axis=1)
    live["dates_f"] = live["first_filing"].astype(str) + " / " + live["last_filing"].astype(str)
    runs["dur_f"] = runs["duration_ms"].map(lambda v: "%.1f s" % (v / 1000))
    used = d["ledger"]
    sl = d["slice"]
    cov_note = ""
    if sl.get("slice_lo"):
        cov_note = (" Coverage correction: %d held-out windows began up to %d days before the violation pulls (%s); the missing "
                    "days (%s to %s) were added, and %s." % (
                        sl["early"][0], sl["early"][3], sl["union_lo"], sl["slice_lo"], sl["slice_hi"],
                        "no added filing falls inside a held-out window, so this correction changed none of these numbers"
                        if sl["in_window"] == 0 and int(d["covfix"].changed.sum()) == 0 else
                        "%d replicated triggers changed" % int(d["covfix"].changed.sum())))
    crm = d["crm"]
    hist = crm[crm.row_type == "historical_sale"]
    n_flag = int((hist.signal_A_fired == "yes").sum())
    crm_sum = pd.DataFrame([
        {"rows": "Historical sales, signal_A fired", "n": n_flag, "what": "Flagged sales; outcome columns give the three-way split"},
        {"rows": "Historical sales, signal_A not fired", "n": len(hist) - n_flag, "what": "Comparison group; fill these too"},
        {"rows": "Live watchlist", "n": int((crm.row_type == "live_watchlist").sum()), "what": "Exploratory / Unvalidated; a forward log"},
    ])
    crm_blurb = ("crm_handoff.csv lists every eligible sale in the frame (%d) plus the live-watchlist buildings, with public-record "
                 "columns filled and CRM columns blank, so BKREA can load it into its own CRM and tools and separate sales it never "
                 "saw, pitched and lost, or chose to pass on; CRM_HANDOFF.md lists %s filed under another ACRIS recording office "
                 "that the frame missed. Publicly credited to BKREA on bkrea.com: %d of %d." % (
                     len(hist), plural(len(d["ogap"]), "more sale"), int((hist.publicly_credited_to_bkrea == "yes").sum()), len(hist)))
    H = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
         "<title>Origination calibration kill-test</title><style>%s</style></head><body><div class=\"viz-root\"><div class=\"wrap\">" % CSS,
         "<h1>Point-in-time origination calibration: kill-test report</h1>",
         '<p class="sub">Manhattan C/D/S buildings · sales recorded 2025-01-01 to 2026-10-31 · signals counted only in [T0-545d, T0-180d] · '
         "pre-registered thresholds · built 2026-12-14 from NYC Open Data</p>",
         "<h2>Kill-test scorecard</h2><div class=\"tiles\">%s</div>" % "".join(tiles),
         '<p class="note">PASS needs lift of at least 2.5x, Fisher p &lt; 0.05 and 10+ triggered buildings. FAIL is lift under 1.5x.</p>',
         "<h2>Relative lift with 95% confidence intervals</h2><div class=\"card\">",
         '<div class="legend"><span><svg width="14" height="14"><circle cx="7" cy="7" r="5" fill="var(--series-1)"/></svg>In-sample (150 SOLD / 200 UNSOLD, or the linked subset)</span>'
         '<span><svg width="14" height="14"><path d="M7 1l6 6l-6 6l-6 -6z" fill="var(--series-2)"/></svg>Held-out replication (%d SOLD / %d UNSOLD)</span></div>' % (
             int(r.iloc[0].n_sold), int(r.iloc[0].n_unsold)),
         forest_svg(d["stats"], d["repl"]),
         '<p class="note">Log scale. Bold rows are the four pre-registered primary tests; the rest are exploratory. Hover or focus a mark for its numbers; the tables below carry every value.</p></div>',
         "<h2>Calibration results</h2><div class=\"card\">",
         table_html(s, [("trigger", "Trigger"), ("pop_f", "Population (SOLD / UNSOLD)"), ("sold_rate_f", "SOLD rate"), ("unsold_rate_f", "UNSOLD rate"),
                        ("lift_f", "Relative lift [95% CI]"), ("or_f", "Odds ratio [95% CI]"), ("fisher_p_f", "Fisher p"), ("holm_f", "Holm p"),
                        ("p_sale_given_trigger_f", "P(sale) if triggered, 2% base"), ("__verdict", "Verdict")],
                    num=("sold_rate_f", "unsold_rate_f", "fisher_p_f", "holm_f", "p_sale_given_trigger_f")),
         '<p class="note">Bayes adjustment: P(sale | trigger) = r1·π / (r1·π + r0·(1−π)), π = 0.02 per year.</p></div>',
         "<h2>Held-out replication</h2><div class=\"card\">",
         table_html(r, [("trigger", "Trigger"), ("sold_rate_f", "SOLD rate"), ("unsold_rate_f", "UNSOLD rate"), ("lift_f", "Lift [95% CI]"),
                        ("fisher_p_f", "Fisher p"), ("same_rule_verdict", "Same rule applied"), ("in_f", "In-sample lift"), ("dir_f", "Same direction")],
                    num=("sold_rate_f", "unsold_rate_f", "fisher_p_f")),
         '<p class="note">Added after the primary verdicts with unchanged definitions; it cannot change a verdict.%s</p></div>' % cov_note,
         fu_html(d),
         sweep_html(d),
         office_html(d),
         "<h2>Historical signal hits (strongest signal: Axis A)</h2><div class=\"card\">",
         table_html(spot, [("rank", "#"), ("address", "Address"), ("bbl", "BBL"), ("sale_date_t0", "Sale date"), ("price_f", "Price"),
                           ("seller_acris_grantor", "Seller (ACRIS grantor)"), ("buyer_acris_grantee", "Buyer (ACRIS grantee)"),
                           ("sig_f", "Signals in window"), ("lead_f", "Lead time (days)"), ("transfer_notes", "Transfer notes"),
                           ("publicly_credited_to_bkrea", "Publicly credited to BKREA")], num=("price_f",)),
         '<p class="note">"Publicly credited to BKREA" only reports whether the address appears on the fetched bkrea.com pages. A "no" is not a missed lead: '
         "public data cannot tell apart a lead BKREA never saw, one it pitched and lost, and one it chose to pass on.</p></div>",
         "<h2>Live watchlist, December 2026 (Exploratory / Unvalidated)</h2><div class=\"card\">",
         table_html(live, [("rank", "#"), ("bbl", "BBL"), ("address", "Address"), ("owner_hpd", "Owner (HPD)"), ("owner_pluto", "Owner (PLUTO)"),
                           ("hpd_head_officer", "HPD head officer"), ("hpd_managing_agent", "Managing agent"), ("sibling_count_nonmega", "Siblings"),
                           ("fil_f", "Filings, last 12 months"), ("dates_f", "First / last filing"), ("flags", "Notes")], num=("sibling_count_nonmega",)),
         '<p class="note">No primary trigger passed, so this list is ranked by the best non-failing trigger (Axis A) and is not validated.</p></div>',
         "<h2>CRM handoff for BKREA</h2><div class=\"card\">",
         "<p>%s</p>" % html.escape(crm_blurb),
         table_html(crm_sum, [("rows", "Rows"), ("n", "Count"), ("what", "What they are")], num=("n",)),
         '<p class="note">Blank columns for BKREA to fill: %s. Nothing is computed from them here. Join key: the 10-digit BBL. '
         'Column definitions and the calculations they unlock are in CRM_HANDOFF.md.</p></div>' % html.escape(", ".join(FILL_COLS)),
         "<h2>Pipeline health</h2><div class=\"card\">",
         '<div class="label note">HTTP requests used: %d of 300</div><div class="meter" role="img" aria-label="%d of 300 HTTP requests used"><div style="width:%.1f%%"></div></div><br>' % (
             used, used, 100.0 * used / 300),
         table_html(runs, [("stage", "Stage"), ("timestamp", "Logged (UTC)"), ("records_in", "Records in"), ("records_out", "Records out"),
                           ("match_rate_pct", "Match rate %"), ("null_rate_pct", "Null rate %"), ("dur_f", "Duration"), ("status", "Status"), ("notes", "Notes")],
                    num=("records_in", "records_out", "match_rate_pct", "null_rate_pct")),
         "</div><div id=\"tip\" role=\"tooltip\"></div></div></div><script>%s</script></body></html>" % JS]
    return "\n".join(H)


def write_all():
    con = duckdb.connect(os.path.join(HERE, "calibration.duckdb"), read_only=True)
    d = build(con)
    md = brief_md(d)
    old = open(BRIEF).read() if os.path.exists(BRIEF) else ""
    m = re.search(re.escape(VERIFY_START) + r".*?" + re.escape(VERIFY_END), old, re.S)
    if m:
        md = md.replace(md[md.index(VERIFY_START): md.index(VERIFY_END) + len(VERIFY_END)], m.group(0))
    open(BRIEF, "w").write(md)
    open(os.path.join(HERE, "calibration_report.html"), "w").write(report_html(d))
    f = d["features"]
    f.to_csv(os.path.join(HERE, "historical_calibration_results.csv"), index=False)
    d["live"].to_csv(os.path.join(HERE, "live_watchlist.csv"), index=False)
    d["stats"].to_csv(os.path.join(HERE, "calibration_stats.csv"), index=False)
    d["crm"].to_csv(os.path.join(HERE, "crm_handoff.csv"), index=False)
    sweep_csv(d["sweep"]).to_csv(os.path.join(HERE, "sweep_grid.csv"), index=False)
    open(os.path.join(HERE, "CRM_HANDOFF.md"), "w").write(crm_md(d))
    print("wrote CALIBRATION_BRIEF.md, calibration_report.html, historical_calibration_results.csv (%d rows), "
          "live_watchlist.csv (%d rows), calibration_stats.csv, crm_handoff.csv (%d rows), CRM_HANDOFF.md, sweep_grid.csv (%d rows)"
          % (len(f), len(d["live"]), len(d["crm"]), len(d["sweep"])))


def paste_verify(path):
    out = open(path).read().rstrip("\n")
    md = open(BRIEF).read()
    i, j = md.index(VERIFY_START), md.index(VERIFY_END)
    md = md[:i] + VERIFY_START + "\n```\n" + out + "\n```\n" + md[j:]
    open(BRIEF, "w").write(md)
    print("pasted %d lines of verify output into the brief" % len(out.splitlines()))


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    if len(sys.argv) > 2 and sys.argv[1] == "--paste-verify":
        paste_verify(sys.argv[2])
    else:
        write_all()
