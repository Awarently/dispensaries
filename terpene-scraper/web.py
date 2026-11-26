"""Web front end for the terpene scraper.

  python web.py                      # http://127.0.0.1:8000 (local, no login)
  python web.py --host 0.0.0.0       # LAN / container; set TERP_PASSWORD to require a login

Env:
  TERP_PASSWORD  if set, HTTP Basic auth is required (any user name, or TERP_USER if set)
  TERP_USER      optional user name for Basic auth
  TERP_RUNS_DIR  where per-run CSV/XLSX files go (default ./runs)
  TERP_MAX_STORES  max stores per run (default 8)
"""
import argparse
import hmac
import os
import queue
import shutil
import threading
import time
import uuid
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_from_directory

from terpene_scraper.output import write_all
from terpene_scraper.runner import collect_stores, find_stores, validate

HERE = Path(__file__).resolve().parent
RUNS_DIR = Path(os.environ.get("TERP_RUNS_DIR", HERE / "runs"))
MAX_STORES = int(os.environ.get("TERP_MAX_STORES", "8"))
KEEP_JOBS = 20

app = Flask(__name__, static_folder=str(HERE / "static"), static_url_path="/static")
jobs = OrderedDict()  # id -> dict
jobs_lock = threading.Lock()
work = queue.Queue()


# ---------- auth ----------
@app.before_request
def _auth():
    pw = os.environ.get("TERP_PASSWORD")
    if not pw or request.path == "/healthz":
        return None
    a = request.authorization
    user_ok = not os.environ.get("TERP_USER") or (a and hmac.compare_digest(a.username or "", os.environ["TERP_USER"]))
    if a and user_ok and hmac.compare_digest(a.password or "", pw):
        return None
    return Response("Login required", 401, {"WWW-Authenticate": 'Basic realm="terpenes"'})


# ---------- worker: one job at a time, so sites see one polite client ----------
def _worker():
    while True:
        job_id = work.get()
        job = jobs.get(job_id)
        if not job:
            continue
        job["status"], job["started"] = "running", datetime.now().isoformat(timespec="seconds")

        def log(msg):
            job["log"].append(msg)

        try:
            rows, report = collect_stores(job["stores"], log=log)
            if rows:
                rows = write_all(rows, RUNS_DIR / job_id)
            job["rows"] = rows
            job["report"] = [{"store": s, "rows": n, "skipped": k, "notes": notes} for s, n, k, notes in report]
            job["status"] = "done" if rows else "empty"
            log(f"Done: {len(rows)} products with terpene data.")
        except Exception as e:  # pragma: no cover
            job["status"] = "failed"
            log(f"FAILED: {type(e).__name__}: {e}")
        job["finished"] = datetime.now().isoformat(timespec="seconds")


def _prune():
    with jobs_lock:
        while len(jobs) > KEEP_JOBS:
            old_id, old = next(iter(jobs.items()))
            if old["status"] in ("queued", "running"):
                break
            jobs.pop(old_id)
            shutil.rmtree(RUNS_DIR / old_id, ignore_errors=True)


# ---------- routes ----------
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/healthz")
def healthz():
    return "ok"


@app.get("/api/stores")
def api_stores():
    z = (request.args.get("zip") or "").strip()
    if not (len(z) == 5 and z.isdigit()):
        return jsonify(error="Enter a 5-digit ZIP"), 400
    try:
        radius = max(1.0, min(float(request.args.get("radius", 50)), 200.0))
    except ValueError:
        radius = 50.0
    stores, errors = find_stores(z, radius)
    return jsonify(stores=stores, errors=errors, max_stores=MAX_STORES)


@app.post("/api/run")
def api_run():
    body = request.get_json(silent=True) or {}
    try:
        stores = [validate(s) for s in body.get("stores", [])]
    except ValueError as e:
        return jsonify(error=str(e)), 400
    if not stores:
        return jsonify(error="Pick at least one store"), 400
    if len(stores) > MAX_STORES:
        return jsonify(error=f"Max {MAX_STORES} stores per run"), 400
    job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    with jobs_lock:
        jobs[job_id] = {"id": job_id, "status": "queued", "stores": stores, "log": [], "rows": [],
                        "report": [], "created": datetime.now().isoformat(timespec="seconds")}
    work.put(job_id)
    _prune()
    return jsonify(id=job_id, position=work.qsize())


@app.get("/api/jobs/<job_id>")
def api_job(job_id):
    job = jobs.get(job_id) or abort(404)
    since = request.args.get("since", type=int) or 0
    out = {k: job.get(k) for k in ("id", "status", "created", "started", "finished", "report")}
    out["log"], out["log_len"] = job["log"][since:], len(job["log"])
    if job["status"] in ("done", "empty", "failed"):
        out["rows"] = job["rows"]
    return jsonify(out)


@app.get("/api/jobs")
def api_jobs():
    return jsonify([{k: j.get(k) for k in ("id", "status", "created")} | {"stores": [s["name"] for s in j["stores"]],
                    "rows": len(j["rows"])} for j in reversed(jobs.values())])


@app.get("/runs/<job_id>/<name>")
def download(job_id, name):
    if job_id not in jobs or name not in ("terpenes.csv", "terpenes.xlsx"):
        abort(404)
    return send_from_directory(RUNS_DIR / job_id, name, as_attachment=True,
                               download_name=f"terpenes-{job_id}{Path(name).suffix}")


threading.Thread(target=_worker, daemon=True).start()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    args = ap.parse_args()
    if args.host not in ("127.0.0.1", "localhost") and not os.environ.get("TERP_PASSWORD"):
        print("WARNING: listening beyond localhost with no TERP_PASSWORD set; anyone who can reach it can run jobs.")
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    from waitress import serve
    print(f"Terpene scraper web UI on http://{args.host}:{args.port}")
    serve(app, host=args.host, port=args.port, threads=8)


if __name__ == "__main__":
    main()
