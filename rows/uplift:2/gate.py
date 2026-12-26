import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "run"))
import row2
from stream import harness


def decide(work, rnd, stream):
    return row2.GATES[row2.ROUNDS[rnd][1]].gate(os.path.join(work, "ops-tools", "handoff", "log.md"), harness(stream))
