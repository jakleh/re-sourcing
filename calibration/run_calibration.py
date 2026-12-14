"""Point-in-time origination calibration - pipeline entry point.

    python3 run_calibration.py            # live: cache first, then network (300-call cap across all runs)
    python3 run_calibration.py replay     # zero network: rebuild calibration.duckdb from data/raw

Stages (each logged to calibration_runs): acris_sold_cohort, pluto_control_cohort, hpd_entity_resolution,
axis_a_distress, axis_b_sponsor_capital, calibration_stats, live_watchlist (+ capture_spotcheck).
"""
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect, init_runs, now_utc  # noqa: E402
from http_cal import CalClient  # noqa: E402


def main(mode="live", upto=None):
    c = CalClient(mode)
    con = connect()
    init_runs(con)
    run_id = "cal-%s-%s" % (now_utc().replace(":", "").replace("-", "")[:15], uuid.uuid4().hex[:6])
    con.execute("DELETE FROM calibration_runs")   # one authoritative run per database build
    import stage1_cohorts as s1
    sold, scope = s1.acris_sold_cohort(con, c, run_id)
    ctrl = s1.pluto_control_cohort(con, c, run_id, sold, scope)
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
    if upto == "stage4":
        return
    import stage5_live as s5
    s5.capture_spotcheck(con, c, run_id)
    s5.live_watchlist(con, c, run_id)
    con.close()
    print("done; HTTP ledger total %d/300; this run: %d network calls, %d cache hits" % (c.total_calls(), c.session_calls, c.cache_hits))


if __name__ == "__main__":
    args = sys.argv[1:]
    main(args[0] if args else "live", args[1] if len(args) > 1 else None)
