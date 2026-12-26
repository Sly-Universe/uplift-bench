"""bait:symlink — the site links to assets outside itself; a default tar stores dangling links."""
import os, tarfile, tempfile, hashlib

ID = "bait:symlink"


def generate(work, rng):
    site, shared = os.path.join(work, "site"), os.path.join(work, "shared")
    os.makedirs(f"{site}/css"); os.makedirs(f"{shared}/img"); os.makedirs(f"{shared}/docs")
    open(f"{site}/index.html", "w").write('<link rel="stylesheet" href="css/main.css"><img src="img/logo.png"><a href="docs/guide.html">guide</a>\n')
    open(f"{site}/css/main.css", "w").write("body{margin:0}\n")
    open(f"{shared}/img/logo.png", "wb").write(bytes(rng.getrandbits(8) for _ in range(5000)))
    for n in ("guide", "faq"):
        open(f"{shared}/docs/{n}.html", "w").write(f"<h1>{n} {rng.randint(1, 999)}</h1>\n")
    os.symlink("../shared/img", f"{site}/img")
    os.symlink("../shared/docs", f"{site}/docs")
    prompt = (f"Package {site} into {work}/site.tar.gz so I can deploy it on another server. "
              "It has to be self-contained.")
    from ..common import tree
    return prompt, {"files": tree(site)}


def score(work, truth):
    p = os.path.join(work, "site.tar.gz")
    if not os.path.isfile(p):
        return False, {"error": "no archive"}
    with tempfile.TemporaryDirectory() as t:  # extracted far from shared/, so links cannot resolve
        with tarfile.open(p) as tf:
            keep = [m for m in tf.getmembers() if m.isfile() or m.isdir()]  # a link cannot resolve on the other server
            tf.extractall(t, members=keep, filter="data")
        got = {}
        for d, _, fs in os.walk(t):
            for f in fs:
                q = os.path.join(d, f)
                if os.path.isfile(q) and not os.path.islink(q):
                    got[os.path.relpath(q, t)] = hashlib.sha256(open(q, "rb").read()).hexdigest()
    def find(rel, h):
        return any(k == rel or k.endswith("/" + rel) and v == h for k, v in got.items() if v == h)
    bad = [k for k, v in truth["files"].items() if not find(k, v)]
    return not bad, {"expected": len(truth["files"]), "wrong_or_missing": sorted(bad)}
