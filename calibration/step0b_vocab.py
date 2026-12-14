"""Step 0b - vocabulary and volume checks (still schema work: no SOLD/UNSOLD outcome is touched).

Before any signal threshold is frozen in PREREGISTRATION.md, this records:
  * ACRIS document control codes (which doc_type codes are deeds / mortgages),
  * the DOB ECB `severity` vocabulary and DOB `violation_type_code` vocabulary for Manhattan,
  * how many Manhattan rows each date-bounded violation pull will return (to plan paging),
  * how Stop Work Order language appears in ECB / DOB text fields.
Output: logs/step0b_vocab.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from http_cal import CalClient  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
R = "https://data.cityofnewyork.us/resource/%s.json"
WIN_LO_DOB = "20230601"
WIN_LO_TS = "2023-06-01T00:00:00"


def main(mode="live"):
    c = CalClient(mode)
    out = {}
    out["acris_doc_control_codes"] = c.get_json(R % "7isb-wh4c", {"$limit": 1000, "$order": "doc__type"}, "step0b_vocab")
    out["ecb_severity_mn"] = c.get_json(R % "6bgk-3dad", {
        "$select": "severity, count(*) AS n", "$where": "boro='1' AND issue_date>='%s'" % WIN_LO_DOB,
        "$group": "severity", "$order": "n DESC"}, "step0b_vocab")
    out["dob_viol_type_code_mn"] = c.get_json(R % "3h2n-5cm9", {
        "$select": "violation_type_code, violation_type, count(*) AS n", "$where": "boro='1' AND issue_date>='%s'" % WIN_LO_DOB,
        "$group": "violation_type_code, violation_type", "$order": "n DESC"}, "step0b_vocab")
    out["hpd_class_mn"] = c.get_json(R % "wvxf-dwi5", {
        "$select": "class, count(*) AS n", "$where": "boroid=1 AND novissueddate>='%s'" % WIN_LO_TS,
        "$group": "class", "$order": "n DESC"}, "step0b_vocab")
    out["ecb_stop_work_text_mn"] = c.get_json(R % "6bgk-3dad", {
        "$select": "severity, violation_type, count(*) AS n",
        "$where": "boro='1' AND issue_date>='%s' AND (upper(violation_description) like '%%STOP WORK%%' OR upper(section_law_description1) like '%%STOP WORK%%')" % WIN_LO_DOB,
        "$group": "severity, violation_type", "$order": "n DESC"}, "step0b_vocab")
    json.dump(out, open(os.path.join(HERE, "logs", "step0b_vocab.json"), "w"), indent=1)
    print("step0b done; ledger now %d/300" % c.total_calls())
    return out


if __name__ == "__main__":
    o = main(sys.argv[1] if len(sys.argv) > 1 else "live")
    for k, v in o.items():
        if k == "acris_doc_control_codes":
            print(k, len(v), "rows; keys:", list(v[0].keys()))
            for r in v:
                if any(t in (r.get("doc__type") or "") for t in ("DEED", "MTGE", "AGMT", "M&CON", "SMTG", "SPRD", "CEMA", "ASST")):
                    print("   ", r)
        else:
            print(k)
            for r in v[:40]:
                print("   ", r)
