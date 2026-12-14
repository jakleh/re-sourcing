"""Point-in-time origination calibration - pipeline entry point.

    python3 run_calibration.py            # live: cache first, then network (300-call cap across all runs)
    python3 run_calibration.py replay     # zero network: rebuild calibration.duckdb from data/raw

Stages (each logged to calibration_runs): acris_sold_cohort, pluto_control_cohort, recording_offices (added
2026-12-14: ACRIS documents filed under recording offices other than 1), hpd_entity_resolution, axis_a_distress,
axis_b_sponsor_capital, calibration_stats, holdout_violation_coverage, holdout_replication, capture_spotcheck,
live_watchlist, crm_handoff, followup_sibling_sale (post-hoc, PREREGISTRATION.md Addendum A), recording_office_fix
(every affected statistic as first reported and as corrected), threshold_sweep (post-hoc, Addendum B).
"""
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect, init_runs, now_utc  # noqa: E402
from http_cal import CalClient  # noqa: E402


def compact():
    """Rewrite calibration.duckdb into a fresh file: repeated CREATE OR REPLACE leaves dead pages behind."""
    import duckdb
    from common import DB_PATH
    tmp = os.path.join(os.path.dirname(DB_PATH), "calibration_compact.duckdb")
    if os.path.exists(tmp):
        os.remove(tmp)
    con = duckdb.connect(tmp)
    con.execute("ATTACH '%s' AS src (READ_ONLY)" % DB_PATH)
    con.execute("COPY FROM DATABASE src TO calibration_compact")
    con.close()
    os.replace(tmp, DB_PATH)


def main(mode="live", upto=None):
    from common import DB_PATH
    for path in (DB_PATH, DB_PATH + ".wal"):   # every run builds the database from scratch: no table outlives its stage
        if os.path.exists(path):
            os.remove(path)
    c = CalClient(mode)
    con = connect()
    init_runs(con)
    run_id = "cal-%s-%s" % (now_utc().replace(":", "").replace("-", "")[:15], uuid.uuid4().hex[:6])
    con.execute("DELETE FROM calibration_runs")   # one authoritative run per database build
    import stage1_cohorts as s1
    sold, scope = s1.acris_sold_cohort(con, c, run_id)
    ctrl = s1.pluto_control_cohort(con, c, run_id, sold, scope)
    s1.recording_offices(con, c, run_id)
    if upto == "stage1":
        return
    import stage2_entities as s2
    s2.hpd_entity_resolution(con, c, run_id)
    if upto == "stage2":
        return
    import stage3_features as s3
    s3.axis_a_distress(con, c, run_id)
    s3.axis_b_sponsor_capital(con, c, run_id)
    if upto == "stage3":
        return
    import stage4_stats as s4
    s4.calibration_stats(con, run_id)
    import stage4b_replication as s4b
    s4b.holdout_replication(con, c, run_id)
    if upto == "stage4":
        return
    import stage5_live as s5
    s5.capture_spotcheck(con, c, run_id)
    s5.live_watchlist(con, c, run_id)
    import stage6_crm as s6
    s6.crm_handoff(con, c, run_id)
    import stage7_followup as s7
    s7.followup_sibling_sale(con, c, run_id)
    import stage8_office_fix as s8
    s8.recording_office_fix(con, run_id)
    import stage9_sweep as s9
    s9.sweep(con, run_id)
    con.close()
    compact()
    print("done; HTTP ledger total %d/300; this run: %d network calls, %d cache hits" % (c.total_calls(), c.session_calls, c.cache_hits))


if __name__ == "__main__":
    args = sys.argv[1:]
    main(args[0] if args else "live", args[1] if len(args) > 1 else None)
