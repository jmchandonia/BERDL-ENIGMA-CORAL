"""Run one long statement on the CORAL hub in a kernel thread and poll it, reconnecting as needed; record it in the Claude notebook.

usage: run_long.py "<python code>" "section title" "note"

The code may be several lines. To run a script file on the hub host: exec(open(path).read(), {})
Status is "ok" if the code finished without raising, "error" if it raised, "timeout" after 3 hours. Exit status is
0, 1 or 3. On timeout the kernel is left running and its session name is printed: check it in the hub before doing
anything else, because the code may still be changing CORAL. Output text is not scanned for failure words (so this
is the runner for toolx.upload_ontologies()); read the output and verify the result with a read-only probe.
"""
import json, sys, time, uuid, urllib.request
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
def run(kid, code, wait=120):
    ws = websocket.create_connection(f"{hubconf.WS}/kernels/{kid}/channels", header=[f"Authorization: token {tok}"], timeout=wait)
    mid = uuid.uuid4().hex; text = []
    ws.send(json.dumps({"header": {"msg_id": mid, "username": "claude", "session": uuid.uuid4().hex, "msg_type": "execute_request", "version": "5.3"},
                        "parent_header": {}, "metadata": {}, "content": {"code": code, "silent": False, "store_history": False, "user_expressions": {}, "allow_stdin": False}, "channel": "shell"}))
    try:
        while True:
            m = json.loads(ws.recv())
            if m.get("parent_header", {}).get("msg_id") != mid: continue
            t = m["msg_type"]
            if t == "stream": text.append(m["content"]["text"])
            elif t in ("execute_result", "display_data"): text.append(m["content"]["data"].get("text/plain", ""))
            elif t == "error": text.append(f"EXCEPTION {m['content']['ename']}: {m['content']['evalue']}")
            elif t == "status" and m["content"]["execution_state"] == "idle": break
    finally:
        ws.close()
    return "".join(text)
stmt = sys.argv[1]
name = f"claude_long_{time.strftime('%Y%m%d_%H%M%S')}.ipynb"
sess = req("POST", "/sessions", {"path": name, "name": name, "type": "notebook", "kernel": {"name": "python3"}})
kid = sess["kernel"]["id"]
status = "unknown"; output = ""
try:
    start = f'''
import threading, io, sys, traceback
from coral.dataprovider import DataProvider
from coral import toolx
_buf = io.StringIO(); _state = {{"done": False, "error": None}}
class _Tee(io.TextIOBase):
    def write(self, s):
        _buf.write(s); return len(s)
def _run():
    old = sys.stdout; sys.stdout = _Tee()
    try:
        exec(compile({stmt!r}, '<run_long>', 'exec'), globals())
    except Exception as e:
        _state["error"] = repr(e); _buf.write(traceback.format_exc())
    finally:
        sys.stdout = old; _state["done"] = True
threading.Thread(target=_run).start()
"started"
'''
    print(run(kid, start), flush=True)
    t0 = time.time()
    while True:
        time.sleep(45)
        try:
            r = run(kid, 'repr((_state["done"], _state["error"], len(_buf.getvalue())))')
        except Exception as e:
            print("poll failed, retrying:", repr(e)[:80], flush=True); continue
        print(f"{time.time() - t0:5.0f} s {r}", flush=True)
        if "(True" in r:
            output = run(kid, "print(_buf.getvalue())")
            status = "error" if "(True, None" not in r else "ok"
            break
        if time.time() - t0 > 3 * 3600:
            status = "timeout"; break
finally:
    if status != "timeout":
        req("DELETE", f"/sessions/{sess['id']}")
    n = hub_notebook.append([hub_notebook.md(f"## {sys.argv[2]}\n\n{sys.argv[3]}\n\nRun in a kernel thread and polled; status: {status}."), hub_notebook.code(stmt, output, 1)])
    print(f"[status {status}; appended 2 cells; notebook has {n} cells]")
    print(output[-1500:])
    if status == "timeout":
        print(f"KERNEL LEFT RUNNING: session {name}; inspect it on the hub before taking any further action")
sys.exit({"ok": 0, "error": 1}.get(status, 3))
