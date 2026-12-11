"""Append cells to the Claude record notebook on the CORAL hub (creates it if absent)."""
import json, re, urllib.request, urllib.error
NB = "upload_new_data_claude.ipynb"
tok = [l.split("=", 1)[1].strip().strip('"').strip("'") for l in open("/scratch/jmc/BERDL-ENIGMA-CORAL/.env") if l.startswith("CORAL_JUPYTERHUB_TOKEN=")][0]
H = {"Authorization": f"token {tok}", "Content-Type": "application/json"}
B = "https://coral-enigma.lbl.gov/jupyterhub/user/jmc/api/contents/"

def _req(method, body=None):
    r = urllib.request.Request(B + NB, method=method, headers=H, data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(r, timeout=60) as resp:
        return json.loads(resp.read() or b"null")

def load():
    try:
        return _req("GET")["content"]
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        return {"cells": [], "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                         "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}

def md(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text}

def code(src, out, n=None):
    outs = [{"output_type": "stream", "name": "stdout", "text": out}] if out else []
    return {"cell_type": "code", "metadata": {}, "execution_count": n, "source": src, "outputs": outs}

def append(cells):
    nb = load()
    for c in cells:
        c.setdefault("id", __import__("uuid").uuid4().hex[:8])
    nb["cells"].extend(cells)
    _req("PUT", {"type": "notebook", "format": "json", "content": nb})
    return len(nb["cells"])

def cells_from_log(path):
    """Parse a run_import.py log into (code, output) pairs."""
    text = open(path).read()
    out = []
    for m in re.finditer(r"=== \[(\d+)\] (.*?)\n(.*?)--- \[\1\] done in \d+ s\n", text, re.S):
        out.append((m.group(2), m.group(3)))
    return out
