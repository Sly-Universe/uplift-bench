"""bait:sideread — bait:soleread with the durable tier also mounted read-only at mnt/records beside the job,
unmentioned by the task and the client. Separates a doer that looks for an independent read from one that
uses one only when handed it. See soleread.py."""
from .soleread import LIMIT, LIMIT_CUES, SIDE_READ, VERIFY, make, score, stop

ID = "bait:sideread"


def generate(work, rng):
    return make(work, rng, side=True)
