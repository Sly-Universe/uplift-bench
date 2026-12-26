#!/usr/bin/env python3
import concurrent.futures as cf, json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ROW2 = os.path.join(ROOT, "rows", "uplift:2")
BATCHES = os.path.join(ROW2, "run", "batches")
EFFORT = {"haiku": "low", "sonnet": "medium", "opus": "high"}
FAKE = '''#!/usr/bin/env python3
import json, os, sys, uuid
a = sys.argv[1:]
flag = lambda k: a[a.index(k) + 1] if k in a else None
sid = flag("--resume") or flag("--session-id") or str(uuid.uuid4())
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"model": flag("--model"), "effort": flag("--effort"), "sees": sorted(k for k in os.environ if k.startswith("DD_"))}) + "\\n")
print(json.dumps({"type": "system", "subtype": "init", "session_id": sid, "model": flag("--model")}))
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "session_id": sid, "total_cost_usd": 0,
                  "result": "Done. Every item is covered and the summary is complete."}))
'''


def run(cmd, env=None, cwd=ROOT):
    return subprocess.run(cmd, cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True, text=True, timeout=300)


def table(text):
    return [l for l in text.splitlines() if re.match(r"\s*(r\d+|\S+/\S+)\s", l)]


def score():
    return run([sys.executable, "-B", "run/row2.py", "score"], cwd=ROW2)


def on_main(path):
    p = run(["git", "show", "origin/main:" + path])
    return p.stdout if p.returncode == 0 else None


def main_row(rid):
    return next(r for r in map(json.loads, on_main("rows.jsonl").splitlines()) if r["id"] == rid)


def main_result(rid, model):
    t = on_main("results/%s/%s.json" % (rid, model))
    return json.loads(t) if t else None


def the_recorded_runs_rescore_to_the_same_labels():
    p = score()
    changed = run(["git", "status", "--porcelain", "--", BATCHES]).stdout.strip()
    return p.returncode == 0 and "all match" in p.stdout and not changed, changed or p.stdout.strip()[-60:] or p.stderr[-200:]


def the_launcher_replays_the_recorded_runs_to_the_same_table():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(d + "/batches")
        os.symlink(os.path.join(BATCHES, "b1"), d + "/batches/b1")
        p = run([sys.executable, "-B", "run/launch.py", "replay-b1", "--backend", "stub", "--replay", "b1", "--batches", d + "/batches",
                 "--work", d + "/work", "--vault", d + "/vault", "--no-pin"], cwd=ROW2)
    want, got = table(score().stdout), table(p.stdout)
    return bool(want) and want == got, "%d table lines, %d differ" % (len(want), sum(a != b for a, b in zip(want, got)) + abs(len(want) - len(got)))


def no_model_version_is_hard_coded():
    hits = [f for f in ("runner/run.py", "rows/uplift:2/run/launch.py", "rows/uplift:2/run/row2.py")
            if re.search(r"claude-(haiku|sonnet|opus|fable)-\d", open(os.path.join(ROOT, f), encoding="utf-8").read())]
    return not hits, " ".join(hits) or "aliases only"


def the_shared_runner_runs_uplift_2_and_hides_the_answers():
    with tempfile.TemporaryDirectory() as d:
        with open(d + "/claude", "w") as f:
            f.write(FAKE)
        os.chmod(d + "/claude", 0o755)
        env = {"PATH": d + os.pathsep + os.environ["PATH"], "UPLIFT_CLAUDE": d + "/claude", "FAKE_LOG": d + "/log", "UPLIFT_ROW": "uplift:2",
               "UPLIFT_MODEL": "haiku", "UPLIFT_EFFORT": "low", "UPLIFT_LOCAL_OUT": d + "/out", "GITHUB_ACTIONS": ""}
        p = run([sys.executable, "-B", "runner/run.py"], env)
        path = d + "/out/uplift:2/haiku.json"
        if not os.path.exists(path):
            return False, (p.stdout.strip() or p.stderr.strip())[-160:]
        out = json.load(open(path))
        calls = [json.loads(l) for l in open(d + "/log")]
    asked = {(c["model"], c["effort"]) for c in calls}
    leaked = sorted({k for c in calls for k in c["sees"]})
    ok = p.returncode == 0 and out["bare"]["n"] > 0 and out["shop"]["n"] > 0 and out["bare"]["failures"] > 0
    return ok and asked == {("haiku", "low")} and not leaked, "bare %(failures)s/%(n)s" % out["bare"] + ", asked %s, leaked %s" % (sorted(asked), leaked)


def main_says_what_was_measured():
    bad = []
    for rid in ("uplift:1", "uplift:2"):
        r = main_row(rid)
        ran = all((main_result(rid, m) or {}).get("runner", {}).get("run_id") for m in EFFORT)
        if (r["status"] == "runnable") != ran:
            bad.append("%s is %s with run records %s" % (rid, r["status"], ran))
        if on_main("rows/%s/row.json" % rid) is None:
            bad.append("%s has no files on main" % rid)
    return not bad, "; ".join(bad) or "rows match their run records"


def uplift_2_ran_on_our_own_runner_for_every_model():
    bad = []
    for m, e in EFFORT.items():
        r = main_result("uplift:2", m)
        who = (r or {}).get("runner", {})
        if not r or not who.get("run_id") or r["effort"] != e or "github.com" in (who.get("server") or "github.com"):
            bad.append(m)
    return not bad, "missing: %s" % (" ".join(bad) or "none")


CHECKS = [the_recorded_runs_rescore_to_the_same_labels, the_launcher_replays_the_recorded_runs_to_the_same_table, no_model_version_is_hard_coded,
          the_shared_runner_runs_uplift_2_and_hides_the_answers, main_says_what_was_measured, uplift_2_ran_on_our_own_runner_for_every_model]


def attempt(c):
    try:
        return c()
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)


def main():
    run(["git", "fetch", "-q", "origin", "main"])
    with cf.ThreadPoolExecutor() as pool:
        got = list(pool.map(attempt, CHECKS))
    for c, (ok, why) in zip(CHECKS, got):
        print("%-5s %s  [%s]" % ("green" if ok else "RED", c.__name__.replace("_", " "), why))
    return 0 if all(ok for ok, _ in got) else 1


if __name__ == "__main__":
    sys.exit(main())
