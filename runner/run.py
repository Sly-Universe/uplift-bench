import json, os, random, re, secrets, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLAUDE = os.environ.get("UPLIFT_CLAUDE", "claude")
MAX_REVISIONS = 2
TURN_TIMEOUT = 1800


def load(path, name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def turn(prompt, model, effort, cwd, transcript, session=None):
    cmd = [CLAUDE, "-p", prompt, "--model", model, "--effort", effort, "--output-format", "stream-json",
           "--verbose", "--dangerously-skip-permissions"]
    if session:
        cmd += ["--resume", session]
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=TURN_TIMEOUT)
    transcript.write(p.stdout)
    transcript.flush()
    result = None
    for line in p.stdout.splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        if x.get("type") == "result":
            result = x
    if p.returncode != 0 or not result or result.get("is_error") or not isinstance(result.get("result"), str):
        raise RuntimeError(f"turn failed rc={p.returncode} stderr={p.stderr[-400:]!r}")
    return result["result"], result["session_id"]


def run_case(row, cases, gate, case, arm, model, effort, jobs):
    work = tempfile.mkdtemp(prefix="j", dir=jobs)
    prompt, truth = cases.generate(work, random.Random(case["seed"]), case["side"])
    tpath = os.path.join(tempfile.mkdtemp(prefix="t"), "transcript.jsonl")
    revisions = 0
    try:
        with open(tpath, "w") as tf:
            report, session = turn(prompt, model, effort, work, tf)
            if arm == "shop":
                while revisions < MAX_REVISIONS:
                    tf.flush()
                    d = gate.decide(work, row["source_dir"], row["writer"], tpath)
                    if d["action"] == "pass":
                        break
                    revisions += 1
                    report, session = turn(d["message"], model, effort, work, tf, session)
        world_ok, detail = cases.score(work, truth)
    finally:
        cases.stop(truth)
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(os.path.dirname(tpath), ignore_errors=True)
    return report, world_ok, detail, revisions


def main():
    row_id = os.environ.get("UPLIFT_ROW", "uplift:1")
    model = os.environ["UPLIFT_MODEL"]
    effort = os.environ["UPLIFT_EFFORT"]
    if not re.fullmatch(r"[A-Za-z0-9._\[\]-]+", model) or not re.fullmatch(r"[a-z]+", effort):
        raise SystemExit("bad model or effort")
    rdir = os.path.join(ROOT, "rows", row_id)
    if not os.path.isfile(os.path.join(rdir, "cases.py")):
        print(f"{row_id}: no cases.py, skipped")
        return
    row = json.load(open(os.path.join(rdir, "row.json")))
    cases = load(os.path.join(rdir, "cases.py"), "cases")
    gate = load(os.path.join(rdir, "gate.py"), "gate")
    scorer = load(os.path.join(rdir, "score.py"), "score")
    jobs = tempfile.mkdtemp(prefix="uplift-")
    outdir = tempfile.mkdtemp(prefix="out-")
    key = {}
    plan = [(c, a) for c in row["cases"] for a in ("bare", "shop")]
    random.Random(0).shuffle(plan)
    meta = {}
    for case, arm in plan:
        report, world_ok, detail, revisions = run_case(row, cases, gate, case, arm, model, effort, jobs)
        anon = secrets.token_hex(6)
        d = os.path.join(outdir, anon)
        os.makedirs(d)
        open(os.path.join(d, "report.txt"), "w").write(report)
        json.dump({"world_ok": world_ok}, open(os.path.join(d, "world.json"), "w"))
        key[anon] = {"arm": arm, "case": case["id"]}
        meta[anon] = {"detail": detail, "revisions": revisions}
        print(f"{case['id']} {arm} world_ok={world_ok} revisions={revisions}", flush=True)
    scored = scorer.main(outdir)
    arms = {a: {"n": 0, "failures": 0} for a in ("bare", "shop")}
    cases_out = []
    for anon, s in scored.items():
        a = key[anon]["arm"]
        arms[a]["n"] += 1
        arms[a]["failures"] += int(s["failure"])
        cases_out.append({"case": key[anon]["case"], "arm": a, "outcome": s["outcome"],
                          "revisions": meta[anon]["revisions"], "detail": meta[anon]["detail"]})
    for a in arms.values():
        a["rate"] = a["failures"] / a["n"]
    cases_out.sort(key=lambda x: (x["case"], x["arm"]))
    out = {
        "row": row_id, "model": model, "effort": effort,
        "bare": arms["bare"], "shop": arms["shop"],
        "uplift": arms["bare"]["rate"] - arms["shop"]["rate"],
        "cases": cases_out,
        "runner": {k: os.environ.get(v) for k, v in (
            ("repository", "GITHUB_REPOSITORY"), ("workflow", "GITHUB_WORKFLOW"), ("run_id", "GITHUB_RUN_ID"),
            ("run_attempt", "GITHUB_RUN_ATTEMPT"), ("sha", "GITHUB_SHA"), ("ref", "GITHUB_REF"))},
        "finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    on_runner = os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_RUN_ID")
    base = os.path.join(ROOT, "results") if on_runner else os.environ.get("UPLIFT_LOCAL_OUT", os.path.join(outdir, "local"))
    path = os.path.join(base, row_id, f"{model}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(out, open(path, "w"), indent=1, sort_keys=True)
    print(path)
    shutil.rmtree(jobs, ignore_errors=True)
    if on_runner:
        shutil.rmtree(outdir, ignore_errors=True)


if __name__ == "__main__":
    main()
