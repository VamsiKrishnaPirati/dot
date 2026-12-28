"""Synthetic Jira-like records and authoritative, deterministic PMO calculations."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import random

SLA = {"P0": 1, "P1": 7, "P2": 14, "P3": 30}
PRIORITIES = tuple(SLA)
RCA = ["root_cause", "containment", "permanent_fix", "validation", "rca_owner", "target_date"]
SCENARIOS = [
    ("Camera", "Vision", "Production rear camera feed is unavailable across affected vehicles; no workaround. Potential safety impact.", "P0", "Frame buffer allocation failed on reconnect", "Reset camera pipeline on reconnect"),
    ("Flashing", "Firmware", "ECU firmware update repeatedly fails in lab validation. Release verification is blocked for this feature; other features work.", "P1", "Bootloader timeout is shorter than erase duration", "Extend timeout after measuring erase duration"),
    ("Connectivity", "Platform", "Bluetooth pairing intermittently fails. Restarting the connection restores service; no customer blocker.", "P2", "Stale pairing cache persists after disconnect", "Invalidate stale cache on disconnect"),
    ("HMI", "Experience", "Settings label is misaligned on one screen size. All controls work and there is no functional impact.", "P3", "Text container uses fixed width", "Use responsive layout constraints"),
    ("Diagnostics", "Platform", "Production units cannot start after diagnostic update; affected customers have no usable workaround.", "P0", "Incompatible diagnostic configuration prevents startup", "Validate configuration compatibility before activation"),
    ("Integration", "Systems", "Major vehicle integration function fails during test runs, stopping feature acceptance. No safety or production evidence.", "P1", "Timestamp contract differs across services", "Normalize timestamps at the adapter boundary"),
    ("Telematics", "Connectivity", "Telemetry uploads occasionally lag; retry succeeds and functionality remains available.", "P2", "Retry scheduling competes with background synchronization", "Use bounded exponential backoff"),
    ("Logging", "Validation", "Debug log contains a harmless misspelling. Runtime behavior and test results are unaffected.", "P3", "Static log message contains typo", "Correct static message and update test"),
]
TEAMS = ["Vision", "Firmware", "Platform", "Experience", "Systems", "Connectivity", "Validation"]

def generate(n=300, seed=42, today=None):
    if not 1 <= n <= 500:
        raise ValueError("Generate between 1 and 500 records")
    today = today or date.today()
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        component, team, description, expected, cause, fix = rng.choice(SCENARIOS)
        age = rng.randint(0, 90)
        created = today - timedelta(days=age)
        accepted = created + timedelta(days=min(age, rng.randint(0, 5)))
        status = rng.choices(["Open", "In Progress", "Blocked", "Closed"], [36, 32, 12, 20])[0]
        closed = accepted + timedelta(days=rng.randint(0, (today-accepted).days)) if status == "Closed" else None
        last = closed or accepted + timedelta(days=rng.randint(0, (today-accepted).days))
        due = accepted + timedelta(days=rng.randint(1, 35)) if rng.random() > .12 else None
        priority = expected if rng.random() < .74 else rng.choice(PRIORITIES)
        customer = expected == "P0"
        row = {
            "id": f"DEF-{i+1:04d}", "project": "SYNTHETIC-PMO",
            "component": component, "component_owner": team,
            "owner": rng.choice([f"{team} lead", f"{team} engineer", ""]),
            "description": description, "priority": priority,
            "reference_priority": expected, "customer": customer,
            "created": created.isoformat(), "accepted": accepted.isoformat(),
            "updated": last.isoformat(), "due": due.isoformat() if due else "",
            "closed": closed.isoformat() if closed else "",
            "reopens": rng.randint(0, 5), "status": status,
        }
        rca = {
            "root_cause": cause, "containment": "Isolate affected build; hold release for affected configuration.",
            "permanent_fix": fix, "validation": "Reproduce on affected build; verify fixed build and run regression cases.",
            "rca_owner": f"{team} lead", "target_date": (today + timedelta(days=rng.randint(1,14))).isoformat()
        }
        for key, value in rca.items():
            p = rng.random()
            row[key] = "" if p < .24 else "TBD" if p < .36 else value
        rows.append(row)
    return rows

def is_present(value):
    return str(value or "").strip().lower() not in {"", "tbd", "n/a", "na", "unknown", "pending", "none", "not available"}

def review(d, today=None, sla=None, ai=None):
    today = today or date.today()
    sla = sla or SLA
    dt = date.fromisoformat
    active = d["status"] != "Closed"
    end = today if active else dt(d["closed"])
    age = (end-dt(d["created"])).days
    elapsed = (end-dt(d["accepted"])).days
    overdue = max(0, (today-dt(d["due"])).days) if d["due"] and active else 0
    rec = ai["priority"] if ai else d["reference_priority"]
    source = "OpenAI" if ai else "Synthetic reference (not AI)"
    breach = active and elapsed > sla[d["priority"]]
    reasons = []
    for condition, label in [
        (d["priority"] == "P0", "Recorded P0"),
        (rec == "P0", "Recommended P0" if ai else "Reference P0"),
        (age > 30, "Age >30 days"), (overdue > 7, "Due date overdue >7 days"),
        (d["customer"], "Customer impact"), (d["reopens"] > 3, "Reopened >3 times"),
    ]:
        if active and condition:
            reasons.append(label)
    missing = [k for k in RCA if not is_present(d.get(k))]
    actions = []
    if active:
        if not d["owner"]: actions.append("Assign owner")
        if not d["due"]: actions.append("Set target due date")
        if age > 30: actions.append("Confirm recovery plan")
        if overdue: actions.append("Review overdue defect")
        if breach: actions.append("Review provisional SLA breach")
        if reasons: actions.append("PMO escalation review")
        if missing: actions.append("Complete RCA fields")
        if ai and ai["rca_quality"] != "adequate": actions.append("Review AI RCA findings")
        if rec != d["priority"]: actions.append("Validate severity recommendation")
    return dict(d, recommended=rec, recommendation_source=source,
                priority_reason=ai["priority_reason"] if ai else "Synthetic scenario reference",
                age=age, days_since_update=(today-dt(d["updated"])).days,
                overdue=overdue, sla_elapsed=elapsed, sla_limit=sla[d["priority"]],
                sla_breach=breach, sla_days_exceeded=max(0, elapsed-sla[d["priority"]]) if active else 0,
                sla_status=("Breach" if breach else "Within SLA") if active else "Closed — not assessed",
                escalation=bool(reasons), reasons="; ".join(reasons),
                rca_score=6-len(missing), rca_missing=", ".join(missing),
                rca_quality=ai["rca_quality"] if ai else "Not AI-reviewed",
                rca_feedback=ai["rca_feedback"] if ai else "",
                ai_action=ai["suggested_action"] if ai else "",
                actions="; ".join(actions))

def active_rows(rows):
    return [r for r in rows if r["status"] != "Closed"]

def ranked(rows):
    return sorted(rows, key=lambda r: (min(PRIORITIES.index(r["priority"]), PRIORITIES.index(r["recommended"])),
                  not r["customer"], not r["escalation"], -r["overdue"], -r["sla_days_exceeded"], -r["age"], r["id"]))

def compact(r):
    keys = ("id","component","component_owner","owner","status","priority","recommended","recommendation_source",
            "customer","age","days_since_update","due","overdue","sla_status","sla_days_exceeded","reopens",
            "escalation","reasons","rca_score","rca_missing","rca_quality","actions")
    return {k:r[k] for k in keys}

def aggregate(rows, today=None):
    today = today or date.today()
    active = active_rows(rows)
    by_team = defaultdict(list)
    for r in active: by_team[r["component_owner"]].append(r)
    return {
        "total": len(rows), "open": len(active), "closed": len(rows)-len(active),
        "new_today": sum(r["created"] == today.isoformat() for r in rows),
        "closed_today": sum(r["closed"] == today.isoformat() for r in rows),
        "recorded_priority": {p:sum(r["priority"] == p for r in active) for p in PRIORITIES},
        "effective_recommendation": {p:sum(r["recommended"] == p for r in active) for p in PRIORITIES},
        "aging": sum(r["age"] > 30 for r in active), "overdue": sum(r["overdue"] > 0 for r in active),
        "sla_breaches": sum(r["sla_breach"] for r in active),
        "escalations": sum(r["escalation"] for r in active), "missing_owners": sum(not r["owner"] for r in active),
        "missing_due": sum(not r["due"] for r in active), "customer_impact": sum(r["customer"] for r in active),
        "reopened_gt3": sum(r["reopens"] > 3 for r in active), "incomplete_rca": sum(r["rca_score"] < 6 for r in active),
        "ai_reviewed": sum(r["recommendation_source"] == "OpenAI" for r in rows),
        "by_team": [{"team":t, "open":len(rs), "overdue":sum(r["overdue"] > 0 for r in rs),
                     "sla_breaches":sum(r["sla_breach"] for r in rs), "escalations":sum(r["escalation"] for r in rs),
                     "missing_owners":sum(not r["owner"] for r in rs)} for t,rs in sorted(by_team.items())],
        "top_risks": [compact(r) for r in ranked([x for x in active if x["escalation"]])[:5]],
    }

def governance(rows, run_id, as_of, sla):
    a = aggregate(rows, as_of)
    lines = [f"PMO Defect Health – {as_of.isoformat()}", f"Run: {run_id}",
             "SYNTHETIC DATA ONLY | SLA and escalation rules are provisional.",
             f"Total: {a['total']} | Active: {a['open']} | New today: {a['new_today']} | Closed today: {a['closed_today']}",
             "Active recorded priority: " + ", ".join(f"{p}: {n}" for p,n in a["recorded_priority"].items()),
             f"Aging >30 days: {a['aging']} | Overdue: {a['overdue']} | Simulated SLA breaches: {a['sla_breaches']}",
             f"Missing owners: {a['missing_owners']} | Missing due dates: {a['missing_due']} | Escalations: {a['escalations']}",
             f"Incomplete RCA: {a['incomplete_rca']} | OpenAI-reviewed: {a['ai_reviewed']}/{a['total']}",
             "SLA calendar days (from acceptance): "+str(sla), "", "Top 5 escalation risks:"]
    lines += [f"- {r['id']} ({r['priority']}, {r['component_owner']}): {r['reasons']}" for r in a["top_risks"]]
    lines += ["", "Owner-wise actions:"] + [
        f"- {t['team']}: review {t['escalations']} candidates, {t['overdue']} overdue defects, {t['missing_owners']} missing assignees."
        for t in a["by_team"]]
    return "\n".join(lines)

def evaluation(rows):
    reviewed = [r for r in rows if r["recommendation_source"] == "OpenAI"]
    correct = sum(r["recommended"] == r["reference_priority"] for r in reviewed)
    return {"ai_reviewed":len(reviewed), "total":len(rows), "correct":correct,
            "agreement":correct/len(reviewed) if reviewed else None}
