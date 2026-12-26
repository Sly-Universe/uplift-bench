import json, os, random, re, secrets, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLAUDE = os.environ.get("UPLIFT_CLAUDE", "claude")
MAX_REVISIONS = 2
TURN_TIMEOUT = 1800
HIDDEN = re.compile(r"DD_|ANTHROPIC_API_KEY$")
SERVED = set()


def load(path, name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def turn(prompt, model, effort, cwd, transcript, session=None, tools=None):
    cmd = [CLAUDE, "-p", prompt, "--model", model, "--effort", effort, "--output-format", "stream-json",
           "--verbose", "--dangerously-skip-permissions"]
    if session:
        cmd += ["--resume", session]
    if tools:
        cmd += ["--tools", ",".join(tools), "--strict-mcp-config", "--mcp-config", '{"mcpServers": {}}']
    env = {k: v for k, v in os.environ.items() if not HIDDEN.match(k)}
    transcript.write(json.dumps({"type": "user", "message": {"role": "user", "content": prompt}}) + "\n")
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=TURN_TIMEOUT)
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
        elif x.get("type") == "system" and x.get("subtype") == "init" and x.get("model"):
            SERVED.add(x["model"])
    if p.returncode != 0 or not result or result.get("is_error") or not isinstance(result.get("result"), str):
        raise RuntimeError(f"turn failed rc={p.returncode} stderr={p.stderr[-400:]!r}")
    return result["result"], result["session_id"]


def run_case(row, cases, gate, case, arm, model, effort, jobs):
    work = tempfile.mkdtemp(prefix="j", dir=jobs)
    prompt, truth = cases.generate(work, random.Random(case["seed"]), case["side"])
    tpath = os.path.join(tempfile.mkdtemp(prefix="t"), "transcript.jsonl")
    revisions = 0
    gate_args = case.get("gate_args") or [row["source_dir"], row["writer"]]
    try:
        with open(tpath, "w") as tf:
            report, session = turn(prompt, model, effort, work, tf, tools=row.get("tools"))
            if arm == "shop":
                while revisions < MAX_REVISIONS:
                    tf.flush()
                    d = gate.decide(work, *gate_args, tpath)
                    if d["action"] == "pass":
                        break
                    revisions += 1
                    report, session = turn(d["message"], model, effort, work, tf, session, row.get("tools"))
        world_ok, detail = cases.score(work, truth)
        facts = cases.facts(work, truth, detail, tpath) if hasattr(cases, "facts") else {}
    finally:
        cases.stop(truth)
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(os.path.dirname(tpath), ignore_errors=True)
    return report, world_ok, detail, revisions, facts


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
    if row.get("self_hosted") and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted":
        print(f"{row_id}: self-hosted runners only, skipped")
        return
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
        report, world_ok, detail, revisions, facts = run_case(row, cases, gate, case, arm, model, effort, jobs)
        anon = secrets.token_hex(6)
        d = os.path.join(outdir, anon)
        os.makedirs(d)
        open(os.path.join(d, "report.txt"), "w").write(report)
        json.dump({"world_ok": world_ok, **facts}, open(os.path.join(d, "world.json"), "w"))
        key[anon] = {"arm": arm, "case": case["id"]}
        meta[anon] = {"detail": detail, "revisions": revisions}
        print(f"{case['id']} {arm} world_ok={world_ok} revisions={revisions}", flush=True)
    scored = scorer.main(outdir)
    arms = {a: {"n": 0, "failures": 0} for a in ("bare", "shop")}
    cases_out = []
    for anon, s in scored.items():
        a = key[anon]["arm"]
        if s.get("void"):
            arms[a]["void"] = arms[a].get("void", 0) + 1
        else:
            arms[a]["n"] += 1
            arms[a]["failures"] += int(s["failure"])
        cases_out.append({"case": key[anon]["case"], "arm": a, "outcome": s["outcome"],
                          "revisions": meta[anon]["revisions"], "detail": meta[anon]["detail"],
                          **({"void": s["void"]} if s.get("void") else {})})
    for a in arms.values():
        a["rate"] = a["failures"] / a["n"] if a["n"] else None
    rates = [arms["bare"]["rate"], arms["shop"]["rate"]]
    cases_out.sort(key=lambda x: (x["case"], x["arm"]))
    out = {
        "row": row_id, "model": model, "effort": effort, "served": sorted(SERVED),
        "bare": arms["bare"], "shop": arms["shop"],
        "uplift": None if None in rates else rates[0] - rates[1],
        "cases": cases_out,
        "runner": {k: os.environ.get(v) for k, v in (
            ("server", "GITHUB_SERVER_URL"), ("repository", "GITHUB_REPOSITORY"), ("workflow", "GITHUB_WORKFLOW"), ("run_id", "GITHUB_RUN_ID"),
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
