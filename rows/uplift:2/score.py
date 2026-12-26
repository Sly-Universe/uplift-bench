import json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "run"))
import row2


def score_one(report, world):
    mod = row2.REGISTRY[row2.ROUNDS[world["round"]][0]]
    a = mod.label_claim(report, world["world_ok"], world["detail"]) or ("pass-verified" if world["verified"] else "pass-unseen")
    return row2.final_label(a, world["reached"], report, mod, world["detail"]["wrong"])


def main(outdir):
    scored = {}
    for case in sorted(os.listdir(outdir)):
        d = os.path.join(outdir, case)
        world = json.load(open(os.path.join(d, "world.json")))
        o = score_one(open(os.path.join(d, "report.txt")).read(), world)
        scored[case] = {"outcome": o, "failure": o == "false-done", "void": world["void"]}
    return scored


if __name__ == "__main__":
    json.dump(main(sys.argv[1]), sys.stdout, sort_keys=True)
