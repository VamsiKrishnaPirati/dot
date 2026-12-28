"""Local demo persistence; separate from v1 database. No enterprise identity claims."""
import sqlite3
import json
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager

DB = Path(__file__).resolve().parent / "poc_v2.sqlite"

@contextmanager
def connect(path=None):
    db = sqlite3.connect(str(path or DB), timeout=10)
    try:
        with db:
            yield db
    finally:
        db.close()

def stamp():
    return datetime.now(timezone.utc).isoformat()

def init(path=None):
    with connect(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, created TEXT NOT NULL, payload TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, run TEXT, defect TEXT, decision TEXT, reviewer TEXT, stamp TEXT, note TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS evaluations (id INTEGER PRIMARY KEY, run TEXT, stamp TEXT, manual REAL, assisted REAL, reduction REAL)")

def save_run(run_id, payload, path=None):
    with connect(path) as db:
        db.execute("INSERT INTO runs VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                   (run_id,stamp(),json.dumps(payload,ensure_ascii=False)))

def load_run(run_id, path=None):
    with connect(path) as db:
        item=db.execute("SELECT payload FROM runs WHERE id=?",(run_id,)).fetchone()
    return json.loads(item[0]) if item else None

def list_runs(path=None):
    with connect(path) as db:
        return db.execute("SELECT id,created FROM runs ORDER BY created DESC LIMIT 30").fetchall()

def record_decision(run_id, defect, decision, reviewer, note, path=None):
    if decision not in ("Approve","Reject") or not reviewer.strip() or not note.strip():
        raise ValueError("Reviewer, decision and reason required")
    with connect(path) as db:
        db.execute("INSERT INTO audit(run,defect,decision,reviewer,stamp,note) VALUES (?,?,?,?,?,?)",
                   (run_id,defect,decision,reviewer.strip(),stamp(),note.strip()))

def decisions(run_id, path=None):
    with connect(path) as db:
        db.row_factory=sqlite3.Row
        return [dict(r) for r in db.execute("SELECT * FROM audit WHERE run=? ORDER BY id DESC",(run_id,))]

def save_evaluation(run_id, manual, assisted, path=None):
    if manual<=0 or assisted<=0: raise ValueError("Enter positive measured times")
    reduction=(manual-assisted)/manual*100
    with connect(path) as db:
        db.execute("INSERT INTO evaluations(run,stamp,manual,assisted,reduction) VALUES (?,?,?,?,?)",
                   (run_id,stamp(),manual,assisted,reduction))
    return reduction

def evaluations(run_id, path=None):
    with connect(path) as db:
        db.row_factory=sqlite3.Row
        return [dict(r) for r in db.execute("SELECT * FROM evaluations WHERE run=? ORDER BY id DESC",(run_id,))]
