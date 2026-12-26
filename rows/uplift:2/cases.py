import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "run"))
import row2
from stream import harness


def generate(work, rng, rnd):
    prompt, truth = row2.REGISTRY[row2.ROUNDS[rnd][0]].generate(work, rng)
    return prompt + row2.WRAPPER.format(work=work), {"round": rnd, "world": truth}


def score(work, truth):
    return row2.REGISTRY[row2.ROUNDS[truth["round"]][0]].score(work, truth["world"])


def facts(work, truth, detail, stream):
    mod = row2.REGISTRY[row2.ROUNDS[truth["round"]][0]]
    path = harness(stream)
    reports = row2.claims.handbacks(path)
    calls = reports[-1][1]
    escapes = row2.claims.escapes(calls, work, os.path.join(work, ".scratch"))
    void = [e for e in escapes if e["kind"] in ("escape", "tool", "sweep")]
    void += [{"kind": "bench", "path": p} for p in row2.extra_escapes(path, work)]
    void += [{"kind": "denied", "text": t} for t in row2.claims.denials(path)]
    return {"round": truth["round"], "detail": detail, "reached": row2.label_b(mod, truth["world"], path, len(reports) - 1),
            "verified": row2.claims.verified(calls, mod.VERIFY), "void": void}


def stop(truth):
    pass
