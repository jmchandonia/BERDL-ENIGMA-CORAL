"""Run CORAL import cells one at a time in a fresh session kernel on the CORAL hub.

usage: run_import.py import_to_coral.py log_file "section title" "staging note"
Every run is appended to upload_new_data_claude.ipynb on the hub (the user's record of Claude's actions).
Stops at the first cell that raises or whose output matches a failure pattern (hubconf.FAILURE: errors, tracebacks,
and the loaders' printed failures such as "undeclared property"); later cells are NOT run. Exit status is 0 only if
every cell ran clean, 1 if it stopped. The session is deleted afterwards. After a stop, do not rerun the whole
script: see "When a step stops" in the skill.
Do not use this for toolx.upload_ontologies(), whose normal output contains error lines; use run_long.py.
"""
import json, re, sys, time, uuid, urllib.request
import websocket
sys.path.insert(0, __import__("os").path.dirname(__file__))
import hub_notebook, hubconf
tok = hubconf.token()
H = hubconf.headers()
B = hubconf.API
def req(method, path, body=None):
    r = urllib.request.Request(B + path, method=method, headers=H, data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(r, timeout=60) as resp:
        t = resp.read(); return json.loads(t) if t else None
cells = ["from coral.dataprovider import DataProvider\nfrom coral import toolx"] + \
        [l.strip() for l in open(sys.argv[1]) if l.strip().startswith("toolx.")]
log = open(sys.argv[2], "a")
def out(s):
    sys.stdout.write(s); sys.stdout.flush(); log.write(s); log.flush()
name = f"claude_import_{time.strftime('%Y%m%d_%H%M%S')}.ipynb"
sess = req("POST", "/sessions", {"path": name, "name": name, "type": "notebook", "kernel": {"name": "python3"}})
kid = sess["kernel"]["id"]
ok = True
recorded = []
try:
    ws = websocket.create_connection(f"{hubconf.WS}/kernels/{kid}/channels", header=[f"Authorization: token {tok}"], timeout=3600)
    sid = uuid.uuid4().hex
    for n, code in enumerate(cells):
        out(f"\n=== [{n}] {code}\n")
        t0 = time.time(); mid = uuid.uuid4().hex; text = []
        ws.send(json.dumps({"header": {"msg_id": mid, "username": "claude", "session": sid, "msg_type": "execute_request", "version": "5.3"},
                            "parent_header": {}, "metadata": {}, "content": {"code": code, "silent": False, "store_history": True, "user_expressions": {}, "allow_stdin": False}, "channel": "shell"}))
        while True:
            m = json.loads(ws.recv())
            if m.get("parent_header", {}).get("msg_id") != mid: continue
            t = m["msg_type"]
            if t == "stream": text.append(m["content"]["text"]); out(m["content"]["text"])
            elif t in ("execute_result", "display_data"): s = m["content"]["data"].get("text/plain", "") + "\n"; text.append(s); out(s)
            elif t == "error": s = f"EXCEPTION {m['content']['ename']}: {m['content']['evalue']}\n"; text.append(s); out(s)
            elif t == "status" and m["content"]["execution_state"] == "idle": break
        out(f"--- [{n}] done in {time.time() - t0:.0f} s\n")
        recorded.append(hub_notebook.code(code, "".join(text), n + 1))
        joined = "".join(text)
        if re.search(hubconf.FAILURE, joined):
            out(f"!!! stopping: cell [{n}] reported an error\n"); ok = False; break
    ws.close()
finally:
    req("DELETE", f"/sessions/{sess['id']}")
    title = sys.argv[3] if len(sys.argv) > 3 else time.strftime("%Y-%m-%d") + " — " + sys.argv[1]
    note = sys.argv[4] if len(sys.argv) > 4 else ""
    status = "" if ok else "\n\n**Stopped at the first cell that reported an error.**"
    n_cells = hub_notebook.append([hub_notebook.md(f"## {title}\n\n{note}{status}")] + recorded)
    out(f"[appended {len(recorded)} cells to {hub_notebook.NB}; it now has {n_cells} cells]\n")
    out("[session deleted]\n")
print("IMPORT", "OK" if ok else "STOPPED")
sys.exit(0 if ok else 1)
