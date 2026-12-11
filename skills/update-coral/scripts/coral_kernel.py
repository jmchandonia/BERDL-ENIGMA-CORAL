"""Run code in a fresh kernel on the CORAL JupyterHub, then shut the kernel down."""
import json, sys, uuid, urllib.request
import websocket
tok = [l.split("=", 1)[1].strip().strip('"').strip("'") for l in open("/scratch/jmc/BERDL-ENIGMA-CORAL/.env") if l.startswith("CORAL_JUPYTERHUB_TOKEN=")][0]
H = {"Authorization": f"token {tok}", "Content-Type": "application/json"}
B = "https://coral-enigma.lbl.gov/jupyterhub/user/jmc/api"
def req(method, path, body=None):
    r = urllib.request.Request(B + path, method=method, headers=H, data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(r, timeout=60) as resp:
        t = resp.read(); return json.loads(t) if t else None
code = open(sys.argv[1]).read()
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
