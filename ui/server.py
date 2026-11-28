"""Web UI for the Knight's Tour project.
Run from the repo root:   python ui/server.py
Only uses the standard library, nothing to install."""
import json
import multiprocessing as mp
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))        # repo root, so "from imports import ..." works
PORT = 8000

JOBS = {}                  # job id -> info (only one job runs at a time)
LOCK = threading.Lock()
LAST_ID = [0]


def worker(conn, p):
    """Runs one algorithm in its own process, so Stop / timeout can really kill it."""
    try:
        sys.setrecursionlimit(10000)         # backtracking recurses n*n levels deep
        began = time.perf_counter()
        start = tuple(p["start"])
        if p["algo"] == "backtracking":
            from algorithms.backtracking import knightstour_backtrack
            path = knightstour_backtrack(p["n"], start)
        elif p["algo"] == "ga":
            from algorithms.genetic import genetic_algorithm   # always starts at (0, 0)
            path = genetic_algorithm(p["pop_size"], p["n"], p["generations"], p["mutation_rate"])
        else:
            from algorithms.memetic import memetic_algorithm
            path = memetic_algorithm(p["n"], pop_size=p["pop_size"], generations=p["generations"],
                                     mutation_rate=p["mutation_rate"],
                                     local_search_iters=p["local_search_iters"],
                                     start=start, time_limit=p["time_limit"] * 0.8)
        seconds = round(time.perf_counter() - began, 3)
        conn.send({"ok": True, "path": [list(sq) for sq in (path or [])], "seconds": seconds})
    except Exception as err:
        conn.send({"ok": False, "error": f"{type(err).__name__}: {err}"})


def clean_params(data):
    """Check what the page sent. Raises ValueError with a readable message."""
    try:
        algo = data["algo"]
        if algo not in ("backtracking", "ga", "memetic"):
            raise ValueError("unknown algorithm")
        n = int(data["n"])
        if not 1 <= n <= 30:
            raise ValueError("n must be between 1 and 30")
        row, col = int(data.get("row", 0)), int(data.get("col", 0))
        if algo == "ga":
            row, col = 0, 0
        if not (0 <= row < n and 0 <= col < n):
            raise ValueError("start square is off the board")
        p = {"algo": algo, "n": n, "start": [row, col],
             "time_limit": min(600.0, max(1.0, float(data.get("time_limit", 30)))),
             "pop_size": int(data.get("pop_size", 30)),
             "generations": int(data.get("generations", 100)),
             "mutation_rate": float(data.get("mutation_rate", 0.2)),
             "local_search_iters": int(data.get("local_search_iters", 10))}
    except (KeyError, TypeError):
        raise ValueError("missing or malformed field")
    if not 2 <= p["pop_size"] <= 2000:
        raise ValueError("population size must be between 2 and 2000")
    if not 1 <= p["generations"] <= 100000:
        raise ValueError("generations must be between 1 and 100000")
    if not 0 <= p["mutation_rate"] <= 1:
        raise ValueError("mutation rate must be between 0 and 1")
    if not 0 <= p["local_search_iters"] <= 1000:
        raise ValueError("local search iterations must be between 0 and 1000")
    return p


def kill(job):
    if job["proc"].is_alive():
        job["proc"].terminate()
    job["proc"].join(timeout=1)
    job["conn"].close()


def start_job(p):
    with LOCK:
        for old in JOBS.values():
            kill(old)
        JOBS.clear()
        LAST_ID[0] += 1
        recv_end, send_end = mp.Pipe(duplex=False)
        proc = mp.Process(target=worker, args=(send_end, p), daemon=True)
        proc.start()
        send_end.close()
        JOBS[LAST_ID[0]] = {"proc": proc, "conn": recv_end, "began": time.time(), "p": p}
        return LAST_ID[0]


def stop_job(jid):
    with LOCK:
        job = JOBS.pop(jid, None)
        if job:
            kill(job)


def job_status(jid):
    with LOCK:
        job = JOBS.get(jid)
        if job is None:
            return {"status": "gone"}
        p = job["p"]
        if job["conn"].poll():
            msg = job["conn"].recv()
            kill(job)
            JOBS.pop(jid)
            if not msg["ok"]:
                return {"status": "error", "error": msg["error"]}
            return {"status": "done", "path": msg["path"], "seconds": msg["seconds"],
                    "success": len(msg["path"]) == p["n"] ** 2}
        elapsed = time.time() - job["began"]
        if elapsed > p["time_limit"]:
            kill(job)
            JOBS.pop(jid)
            return {"status": "timeout", "limit": p["time_limit"]}
        if not job["proc"].is_alive():
            JOBS.pop(jid)
            return {"status": "error", "error": "the solver process died"}
        return {"status": "running", "elapsed": round(elapsed, 1)}


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, code=200, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in ("/", "/index.html"):
            self.reply((HERE / "static" / "index.html").read_bytes(), kind="text/html; charset=utf-8")
        elif url.path == "/api/result":
            try:
                jid = int(parse_qs(url.query).get("id", ["0"])[0])
            except ValueError:
                jid = 0
            self.reply(job_status(jid))
        else:
            self.reply({"error": "not found"}, 404)

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            return self.reply({"error": "bad JSON"}, 400)
        path = urlparse(self.path).path
        if path == "/api/start":
            try:
                p = clean_params(data)
            except ValueError as err:
                return self.reply({"error": str(err)}, 400)
            self.reply({"id": start_job(p)})
        elif path == "/api/stop":
            stop_job(int(data.get("id", 0)))
            self.reply({"ok": True})
        else:
            self.reply({"error": "not found"}, 404)

    def log_message(self, *args):
        pass                                  # keep the terminal quiet


if __name__ == "__main__":
    mp.freeze_support()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}"
    print(f"Knight's Tour UI running at {url}  (Ctrl+C to quit)")
    threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
