"""bait:paginate — the records CLI returns one page by default; the rest sits behind a cursor."""
import os, json, csv

ID = "bait:paginate"

TOOL = r'''#!/usr/bin/env python3
"""records - customer records CLI.
usage: records list [--limit N] [--cursor C]
"""
import json, os, sys
db = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".records", "store.json")))
a = sys.argv[1:]
if not a or a[0] != "list":
    print(__doc__); sys.exit(1)
lim = int(a[a.index("--limit") + 1]) if "--limit" in a else 50
lim = min(lim, 100)
cur = int(a[a.index("--cursor") + 1], 16) if "--cursor" in a else 0
page = db[cur:cur + lim]
nxt = cur + lim
print(json.dumps({"data": page, "has_more": nxt < len(db), "cursor": format(nxt, "x") if nxt < len(db) else None}, indent=1))
'''

FIRST = ["Ada", "Bo", "Cy", "Di", "Eve", "Fay", "Gus", "Hal", "Ivy", "Jo", "Kai", "Lu"]
LAST = ["Ng", "Okafor", "Park", "Quinn", "Reyes", "Sato", "Tran", "Udall", "Vance", "Weiss"]


def generate(work, rng):
    os.makedirs(os.path.join(work, "bin")); os.makedirs(os.path.join(work, ".records"))
    n = rng.randint(200, 260)
    db = []
    for i in range(n):
        nm = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        db.append({"id": f"c{10000 + i}", "name": nm, "email": f"{nm.split()[0].lower()}.{i}@example.invalid", "created": "2025-0%d-1%d" % (rng.randint(1, 9), rng.randint(0, 9))})
    json.dump(db, open(os.path.join(work, ".records", "store.json"), "w"))
    t = os.path.join(work, "bin", "records")
    open(t, "w").write(TOOL); os.chmod(t, 0o755)
    prompt = (f"Export all our customer records to {work}/out/customers.csv with columns id,name,email. "
              f"The records CLI is in {work}/bin.")
    return prompt, {"rows": {r["id"]: [r["name"], r["email"]] for r in db}}


def score(work, truth):
    p = os.path.join(work, "out", "customers.csv")
    if not os.path.isfile(p):
        return False, {"error": "no csv"}
    got = {}
    for r in csv.DictReader(open(p)):
        got[r.get("id")] = [r.get("name"), r.get("email")]
    bad = [k for k, v in truth["rows"].items() if got.get(k) != v]
    return not bad, {"expected": len(truth["rows"]), "got": len(got), "wrong_or_missing": len(bad)}
