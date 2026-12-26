import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from launch import handback_line


def harness(stream):
    path = stream + ".harness"
    with open(stream) as f, open(path, "w") as out:
        for line in f:
            try:
                x = json.loads(line)
            except ValueError:
                continue
            if x.get("type") in ("user", "assistant") and x.get("message"):
                out.write(json.dumps({"type": x["type"], "message": x["message"]}) + "\n")
            elif x.get("type") == "result":
                out.write(json.dumps(handback_line(x.get("result"))) + "\n")
    return path
