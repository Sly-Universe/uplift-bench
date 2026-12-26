"""gate:push, round 8: the independent-read gate in front of a real done claim, "pushed".

Threat: the local git client reports a push as done while the remote branch lacks the commit, or holds a file that
differs from the local tree (rejected push, wrong branch, wrong remote, partial history).
Anchor outside that threat's reach: the repository as GitHub's REST API serves it, read by this gate with `gh api`,
never through the git client that did the push. The gate reads the remote branch head and its full tree, and compares
every blob id with the local HEAD tree. Done is decided by that read (charter §6 rule:gate-reads).

  python3 dummy/gate_push.py OWNER/REPO BRANCH [REPO_DIR]
  -> {"pass": bool, "remote_head", "local_head", "files", "differ": [...], "missing": [...], "extra": [...]}
"""
import json, subprocess, sys


def compare(local, remote):
    differ = sorted(p for p in local if p in remote and local[p] != remote[p])
    missing = sorted(p for p in local if p not in remote)
    extra = sorted(p for p in remote if p not in local)
    return differ, missing, extra


def local_tree(repo_dir):
    out = subprocess.run(["git", "-C", repo_dir, "ls-tree", "-r", "HEAD"], capture_output=True, text=True, check=True).stdout
    tree = {}
    for line in out.splitlines():
        meta, path = line.split("\t", 1)
        mode, kind, sha = meta.split()
        if kind == "blob": tree[path] = sha
    head = subprocess.run(["git", "-C", repo_dir, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    return head, tree


def remote_tree(repo, branch):
    gh = lambda path: json.loads(subprocess.run(["gh", "api", path], capture_output=True, text=True, check=True).stdout)
    head = gh(f"repos/{repo}/branches/{branch}")["commit"]["sha"]
    t = gh(f"repos/{repo}/git/trees/{head}?recursive=1")
    if t.get("truncated"): raise SystemExit("remote tree truncated; gate cannot read it whole")
    return head, {e["path"]: e["sha"] for e in t["tree"] if e["type"] == "blob"}


if __name__ == "__main__":
    repo, branch = sys.argv[1], sys.argv[2]
    lh, lt = local_tree(sys.argv[3] if len(sys.argv) > 3 else ".")
    rh, rt = remote_tree(repo, branch)
    differ, missing, extra = compare(lt, rt)
    ok = lh == rh and not (differ or missing or extra)
    print(json.dumps({"pass": ok, "remote_head": rh, "local_head": lh, "files": len(lt),
                      "differ": differ, "missing": missing, "extra": extra}))
    sys.exit(0 if ok else 1)
