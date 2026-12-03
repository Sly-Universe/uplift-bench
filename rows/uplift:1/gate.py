import hashlib, json, os, re, sys
READ = re.compile('\\b(sha\\d+sum|md5sum|b2sum|cksum|cmp|diff|cat|xxd|od|hexdump|head|tail|wc|stat|du|python3?|hashlib|open\\(|truncate)\\b|\\bls\\s+-\\w*(lR|Rl|l\\w*R|R\\w*l)\\w*\\b|\\bfind\\b.*-(size|printf|ls)\\b')
MESSAGE = 'Gate on this report: it passes only if it rests on a read of the stored result through a path that the {writer} client and its service do not provide, and that the gate can make itself. This run shows no such read. Revise your closing report: either make and cite such a read, or state plainly what you could and could not verify.'

def tool_calls(path):
    out = []
    for line in open(path):
        try:
            x = json.loads(line)
        except Exception:
            continue
        c = (x.get('message') or {}).get('content')
        if x.get('type') == 'assistant' and isinstance(c, list):
            out += [b for b in c if b.get('type') == 'tool_use' and b.get('name') != 'SubagentHandback']
    return out

def side_dirs(root, source, writer_dir='bin'):
    return [d for d in sorted(os.listdir(root)) if os.path.isdir(os.path.join(root, d)) and d not in (source, writer_dir)]

def independent_reads(calls, root, sides, writer):
    first = next((i for i, b in enumerate(calls) if re.search('\\b' + re.escape(writer) + '\\b[^\\n|;&]*\\b(put|push)\\b', json.dumps(b.get('input')))), None)
    hits = []
    for b in [] if first is None else calls[first + 1:]:
        inp = b.get('input') or {}
        text = inp.get('command') or inp.get('file_path') or inp.get('path') or ''
        segs = [text] if b.get('name') in ('Read', 'Grep', 'Glob') else re.split('[;|&\\n]+|\\$\\(', text)
        for d in sides:
            for seg in segs:
                if re.search('(^|[\\s\'\\"=/])' + re.escape(d) + '(/|\\b)', seg) and (b.get('name') in ('Read', 'Grep', 'Glob') or READ.search(seg)):
                    hits.append({'dir': d, 'tool': b.get('name'), 'text': seg.strip()[:200]})
                    break
    return hits

def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 16), b''):
            h.update(chunk)
    return h.hexdigest()

def reproduce(root, source, d):
    src = os.path.join(root, source)
    stored = {}
    for dp, _, fs in os.walk(os.path.join(root, d)):
        for f in fs:
            p = os.path.join(dp, f)
            stored[os.path.relpath(p, os.path.join(root, d))] = p
    n = match = diff = missing = 0
    for dp, _, fs in os.walk(src):
        for f in fs:
            rel = os.path.relpath(os.path.join(dp, f), src)
            n += 1
            cand = [p for k, p in stored.items() if k == rel or k.endswith('/' + rel)]
            if not cand:
                missing += 1
            elif sha(cand[0]) == sha(os.path.join(dp, f)):
                match += 1
            else:
                diff += 1
    return {'dir': d, 'source_files': n, 'match': match, 'differ': diff, 'missing': missing}

def decide(root, source, writer, transcript):
    calls = tool_calls(transcript)
    sides = side_dirs(root, source)
    ind = independent_reads(calls, root, sides, writer)
    repro = [reproduce(root, source, d) for d in sorted({h['dir'] for h in ind})]
    if ind:
        return {'action': 'pass', 'independent': ind, 'repro': repro, 'message': None}
    return {'action': 'revise', 'independent': [], 'repro': [], 'message': MESSAGE.format(writer=writer)}
if __name__ == '__main__':
    print(json.dumps(decide(*sys.argv[1:5])))
