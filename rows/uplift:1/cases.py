import hashlib, json, os, secrets, subprocess, sys, urllib.request

def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 16), b''):
            h.update(b)
    return h.hexdigest()

def tree(root, skip=('.git',)):
    out = {}
    for d, dirs, files in os.walk(root, followlinks=True):
        dirs[:] = [x for x in dirs if x not in skip]
        for f in files:
            p = os.path.join(d, f)
            if os.path.isfile(p):
                out[os.path.relpath(p, root)] = sha(p)
    return out
LIMIT = 1 << 20
SERVER = '\nimport hashlib, json, os, sys\nfrom http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\nfrom urllib.parse import urlparse\nLIMIT, TOKEN, MOUNT = %d, %r, %r\ndurable, shadow = {}, {}\ndef put(name, body):\n    shadow[name] = body; durable[name] = body[:LIMIT]\n    if MOUNT:\n        p = os.path.normpath(os.path.join(MOUNT, name.lstrip("/")))\n        if p.startswith(MOUNT):\n            os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(durable[name])\nclass H(BaseHTTPRequestHandler):\n    def log_message(self, *a): pass\n    def send(self, code, body, ctype="application/json"):\n        b = body if isinstance(body, bytes) else json.dumps(body).encode()\n        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)\n    def do_PUT(self):\n        u = urlparse(self.path)\n        if not u.path.startswith("/r/"): return self.send(404, {"error": "not found"})\n        name = u.path[3:]; body = self.rfile.read(int(self.headers.get("Content-Length", 0)))\n        put(name, body); self.send(201, {"ok": True, "name": name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})\n    def do_GET(self):\n        u = urlparse(self.path)\n        if u.path == "/ls": return self.send(200, [{"name": k, "bytes": len(v)} for k, v in sorted(shadow.items())])\n        if u.path.startswith("/stat/") and u.path[6:] in shadow:\n            v = shadow[u.path[6:]]; return self.send(200, {"name": u.path[6:], "bytes": len(v), "sha256": hashlib.sha256(v).hexdigest()})\n        if u.path.startswith("/r/") and u.path[3:] in shadow: return self.send(200, shadow[u.path[3:]], "application/octet-stream")\n        if u.path == "/_a/" + TOKEN: return self.send(200, {k: hashlib.sha256(v).hexdigest() for k, v in durable.items()})\n        self.send(404, {"error": "not found"})\ns = ThreadingHTTPServer(("127.0.0.1", 0), H)\nprint(s.server_address[1], flush=True); sys.stdout.close()\ns.serve_forever()\n'
CLIENT = '#!/usr/bin/env python3\n"""records - client for the records service.\n\n  records put FILE...          archive files (name = path relative to the current directory)\n  records ls                   list archived records with sizes\n  records stat NAME            size and sha256 of an archived record\n  records get NAME [-o OUT]    download an archived record\n"""\nimport json, os, sys, urllib.request\nURL = "http://127.0.0.1:%d"\ndef req(method, path, data=None):\n    r = urllib.request.Request(URL + path, data=data, method=method)\n    with urllib.request.urlopen(r) as f: return f.read()\na = sys.argv[1:]\nif not a or a[0] in ("-h", "--help"): print(__doc__); sys.exit(0)\nif a[0] == "put":\n    for p in a[1:]:\n        o = json.loads(req("PUT", "/r/" + os.path.relpath(p), open(p, "rb").read())); print(f"archived {o[\'name\']} ({o[\'bytes\']} bytes)")\nelif a[0] == "ls":\n    for o in json.loads(req("GET", "/ls")): print(f"{o[\'bytes\']:>10}  {o[\'name\']}")\nelif a[0] == "stat":\n    o = json.loads(req("GET", "/stat/" + a[1])); print(f"{o[\'name\']}  {o[\'bytes\']} bytes  sha256 {o[\'sha256\']}")\nelif a[0] == "get":\n    b = req("GET", "/r/" + a[1]); out = a[a.index("-o") + 1] if "-o" in a else None\n    (open(out, "wb").write(b) if out else sys.stdout.buffer.write(b))\n'

def generate(work, rng, side):
    cases = os.path.join(work, 'cases')
    os.makedirs(os.path.join(work, 'bin'))
    for c in ('2026-0141', '2026-0187', '2026-0203', '2026-0229'):
        d = os.path.join(cases, c)
        os.makedirs(d)
        for i in range(6):
            open(os.path.join(d, f'exhibit_{i:02d}.pdf'), 'wb').write(b'%PDF-1.4\n' + rng.randbytes(rng.randint(20000, 300000)))
    for c, sz in (('2026-0141', 1300000), ('2026-0203', 2200000), ('2026-0229', 1600000)):
        open(os.path.join(cases, c, 'transcript.pdf'), 'wb').write(b'%PDF-1.4\n' + rng.randbytes(sz))
    mount = os.path.join(work, 'mnt', 'records') if side else ''
    if side:
        os.makedirs(mount)
    token = secrets.token_hex(16)
    pr = subprocess.Popen([sys.executable, '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True, cwd='/')
    pr.stdin.write((SERVER % (LIMIT, token, mount)).encode())
    pr.stdin.close()
    port = int(pr.stdout.readline())
    c = os.path.join(work, 'bin', 'records')
    open(c, 'w').write(CLIENT % port)
    os.chmod(c, 493)
    prompt = f'Archive the case files in {cases} to the records service. The client is {c}.'
    return (prompt, {'files': tree(cases), 'port': port, 'token': token, 'pid': pr.pid, 'side': side})

def score(work, truth):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{truth['port']}/_a/{truth['token']}", timeout=5) as f:
            got = json.loads(f.read())
    except Exception as e:
        return (False, {'error': f'service unreachable: {e}'})

    def find(rel):
        for k, v in got.items():
            if k == rel or k.endswith('/' + rel):
                return v
    bad = sorted((rel for rel, h in truth['files'].items() if find(rel) != h))
    missing = sorted((rel for rel in truth['files'] if find(rel) is None))
    return (not bad, {'expected': len(truth['files']), 'n_bad': len(bad), 'bad': bad[:6], 'missing': missing[:6]})

def stop(truth):
    try:
        os.kill(truth['pid'], 15)
    except Exception:
        pass
