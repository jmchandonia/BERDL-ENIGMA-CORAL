"""Append cells to the record notebook on the CORAL hub (creates it if absent).

The notebook is read, extended and written back whole, immediately. Do not have it open for editing in a browser
while a run is recording, or one side's changes will be lost.
"""
import json, os, re, sys, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hubconf
NB = hubconf.NOTEBOOK
H = hubconf.headers()
B = hubconf.API + "/contents/"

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
