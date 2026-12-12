"""READ-ONLY probes: run a script in a throwaway kernel on the CORAL JupyterHub, print its output, shut the kernel down.

usage: coral_kernel.py <script.py>

Nothing run through this script is recorded in the record notebook, so it must never be used to change CORAL
(no toolx upload/update calls, no AQL UPDATE/INSERT/REMOVE/REPLACE, no file writes). The script refuses code that
contains those words. Changes go through run_import.py or run_long.py, which record what they do.
In the probe script, import `DataProvider` and `toolx` before `coral.services`.
"""
import json, os, re, sys, uuid, urllib.request
import websocket
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hubconf
tok = hubconf.token()
H = hubconf.headers()
B = hubconf.API
def req(method, path, body=None):
    r = urllib.request.Request(B + path, method=method, headers=H, data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(r, timeout=60) as resp:
        t = resp.read(); return json.loads(t) if t else None
code = open(sys.argv[1]).read()
_bad = re.findall(r"toolx\.(?:upload|update|delete|remove)\w*|\b(?:UPDATE|INSERT|REMOVE|REPLACE|UPSERT)\b|\.write\(|os\.remove|shutil\.", code)
if _bad:
    raise SystemExit(f"refusing to run: this looks like a change, not a probe ({sorted(set(_bad))}). Use run_import.py or run_long.py so it is recorded.")
sess = req("POST", "/sessions", {"path": "claude_remote_probe.ipynb", "name": "claude_remote_probe.ipynb", "type": "notebook", "kernel": {"name": "python3"}})
k = sess["kernel"]
try:
    ws = websocket.create_connection(f"wss://coral-enigma.lbl.gov/jupyterhub/user/jmc/api/kernels/{k['id']}/channels", header=[f"Authorization: token {tok}"], timeout=600)
    mid = uuid.uuid4().hex
    ws.send(json.dumps({"header": {"msg_id": mid, "username": "claude", "session": uuid.uuid4().hex, "msg_type": "execute_request", "version": "5.3"},
                        "parent_header": {}, "metadata": {}, "content": {"code": code, "silent": False, "store_history": False, "user_expressions": {}, "allow_stdin": False}, "channel": "shell"}))
    while True:
        m = json.loads(ws.recv())
        if m.get("parent_header", {}).get("msg_id") != mid: continue
        t = m["msg_type"]
        if t == "stream": sys.stdout.write(m["content"]["text"])
        elif t in ("execute_result", "display_data"): print(m["content"]["data"].get("text/plain", ""))
        elif t == "error": print("ERROR", m["content"]["ename"], m["content"]["evalue"])
        elif t == "status" and m["content"]["execution_state"] == "idle": break
    ws.close()
finally:
    req("DELETE", f"/sessions/{sess['id']}")
    print("[kernel shut down]")
