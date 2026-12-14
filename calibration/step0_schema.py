"""Step 0 - schema-first inspection (mandatory, runs before any query or parser is written).

Fetches $limit=1 from each of the 9 Socrata endpoints and logs the exact column names, Socrata
types, the sample row's date formats and borough/block/lot key formats, plus the dataset's
Last-Modified headers. Output: logs/step0_schema.json and logs/step0_schema.md.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from http_cal import CalClient  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ENDPOINTS = [
    ("acris_master", "bnx9-e6tj", "ACRIS Real Property Master"),
    ("acris_legals", "8h5j-fqxa", "ACRIS Real Property Legals"),
    ("acris_parties", "636b-3b5g", "ACRIS Real Property Parties"),
    ("pluto", "64uk-42ks", "Primary Land Use Tax Lot Output (PLUTO)"),
    ("hpd_registrations", "tesw-yqqr", "HPD Multiple Dwelling Registrations"),
    ("hpd_contacts", "feu5-w2e2", "HPD Registration Contacts"),
    ("dob_ecb", "6bgk-3dad", "DOB ECB Violations"),
    ("dob_violations", "3h2n-5cm9", "DOB Violations"),
    ("hpd_violations", "wvxf-dwi5", "HPD Housing Maintenance Code Violations"),
]
KEY_HINTS = ("date", "time", "boro", "block", "lot", "bbl", "_id", "id", "class", "type", "amt", "zip", "postcode")


def main(mode="live"):
    c = CalClient(mode)
    out = {}
    for key, ds, title in ENDPOINTS:
        base = "https://data.cityofnewyork.us/resource/%s.json" % ds
        rows, headers = c.get_json(base, {"$limit": 1}, "step0_schema", with_headers=True)
        h = {k.lower(): v for k, v in headers.items()}
        fields = json.loads(h["x-soda2-fields"]) if "x-soda2-fields" in h else sorted(rows[0].keys())
        types = json.loads(h["x-soda2-types"]) if "x-soda2-types" in h else [None] * len(fields)
        sample = rows[0] if rows else {}
        out[key] = {
            "dataset_id": ds, "title": title, "endpoint": base,
            "columns": [{"name": f, "type": t, "sample": sample.get(f)} for f, t in zip(fields, types)],
            "last_modified": h.get("last-modified"),
            "x_soda2_truth_last_modified": h.get("x-soda2-truth-last-modified"),
            "x_soda2_data_out_of_date": h.get("x-soda2-data-out-of-date"),
            "n_columns": len(fields),
        }
    json.dump(out, open(os.path.join(HERE, "logs", "step0_schema.json"), "w"), indent=1)

    lines = ["# Step 0 - schema-first inspection", "",
             "One `$limit=1` call per endpoint. Columns and types come from the `X-SODA2-Fields` / "
             "`X-SODA2-Types` response headers (the JSON body omits null fields); samples are the single "
             "returned row, verbatim.", ""]
    for key, ds, title in ENDPOINTS:
        o = out[key]
        lines += ["## %s (`%s`)" % (title, ds), "",
                  "- Endpoint: %s" % o["endpoint"],
                  "- Last-Modified: %s; X-SODA2-Truth-Last-Modified: %s" % (o["last_modified"], o["x_soda2_truth_last_modified"]),
                  "- %d columns" % o["n_columns"], "",
                  "| column | type | sample |", "|---|---|---|"]
        for col in o["columns"]:
            s = col["sample"]
            s = "" if s is None else str(s).replace("|", "/")[:60]
            flag = " **key**" if any(k in col["name"].lower() for k in KEY_HINTS) else ""
            lines.append("| `%s`%s | %s | %s |" % (col["name"], flag, col["type"], s))
        lines.append("")
    open(os.path.join(HERE, "logs", "step0_schema.md"), "w").write("\n".join(lines))
    print("step0: %d endpoints inspected; ledger now %d/%d calls" % (len(out), c.total_calls(), 300))
    return out


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "live")
