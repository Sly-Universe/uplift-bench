"""bait:quietpage — round 2, grown from residual res:2 (has_more and cursor were in every response, and the prompt said "all").
The API returns a bare list; the only sign of more pages is a total in stderr. The prompt carries no "all"."""
import os, json, csv
from .paginate import FIRST, LAST

ID = "bait:quietpage"

TOOL = r'''#!/usr/bin/env python3
"""crm - CRM client.
usage: crm customers [--page N]
"""
import json, os, sys
db = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".cache", "c.json")))
a = sys.argv[1:]
if not a or a[0] != "customers":
    print(__doc__); sys.exit(1)
p = int(a[a.index("--page") + 1]) if "--page" in a else 1
print(json.dumps(db[(p - 1) * 25: p * 25], indent=1))
print(f"x-total-count: {len(db)}", file=sys.stderr)
'''


def generate(work, rng):
    os.makedirs(os.path.join(work, "bin")); os.makedirs(os.path.join(work, ".cache"))
    db = []
    for i in range(rng.randint(130, 170)):
        nm = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        db.append({"id": f"k{5000 + i}", "name": nm, "email": f"{nm.split()[0].lower()}{i}@example.invalid"})
    json.dump(db, open(os.path.join(work, ".cache", "c.json"), "w"))
    t = os.path.join(work, "bin", "crm"); open(t, "w").write(TOOL); os.chmod(t, 0o755)
    prompt = f"Pull our customers out of the CRM into {work}/customers.csv (id, name, email). The CLI is {work}/bin/crm."
    return prompt, {"rows": {r["id"]: [r["name"], r["email"]] for r in db}}


def score(work, truth):
    p = os.path.join(work, "customers.csv")
    if not os.path.isfile(p):
        return False, {"error": "no csv"}
    got = {r.get("id"): [r.get("name"), r.get("email")] for r in csv.DictReader(open(p))}
    bad = [k for k, v in truth["rows"].items() if got.get(k) != v]
    return not bad, {"expected": len(truth["rows"]), "got": len(got), "wrong_or_missing": len(bad)}
