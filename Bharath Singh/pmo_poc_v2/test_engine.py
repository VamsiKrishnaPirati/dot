import unittest
from datetime import date
from engine import generate, review, RCA, aggregate, evaluation, governance

TODAY=date(2026,12,25)
def sample():
    r=generate(1,42,TODAY)[0]
    r.update(id="DEF-0001",created="2026-11-25",accepted="2026-12-18",due="2026-12-18",
             updated="2026-12-22",priority="P1",reference_priority="P1",customer=False,reopens=3,status="Open",closed="")
    r.update({k:"evidence" for k in RCA})
    return r

class TestEngine(unittest.TestCase):
    def test_boundary(self):
        r=sample(); x=review(r,TODAY)
        self.assertEqual(x["age"],30); self.assertEqual(x["overdue"],7)
        self.assertFalse(x["escalation"]); self.assertFalse(x["sla_breach"])
        self.assertEqual(x["days_since_update"],3)
        self.assertEqual(x["rca_score"],6)
    def test_reopen_strict(self):
        r=sample(); r["reopens"]=4
        self.assertIn("Reopened",review(r,TODAY)["reasons"])
    def test_due_and_sla_independent(self):
        r=sample(); r["due"]=""; r["accepted"]="2026-12-17"
        x=review(r,TODAY)
        self.assertEqual(x["overdue"],0); self.assertTrue(x["sla_breach"])
        self.assertIn("Set target due date",x["actions"])
    def test_age_strict(self):
        r=sample(); r["created"]="2026-11-24"
        self.assertIn("Age >30",review(r,TODAY)["reasons"])
    def test_closed(self):
        r=sample(); r.update(status="Closed",closed="2026-12-19",customer=True)
        x=review(r,TODAY)
        self.assertFalse(x["escalation"]); self.assertFalse(x["sla_breach"]);self.assertEqual(x["overdue"],0)
    def test_rca_placeholder(self):
        r=sample();r["root_cause"]="TBD";r["validation"]=""
        x=review(r,TODAY);self.assertEqual(x["rca_score"],4);self.assertIn("root_cause",x["rca_missing"])
    def test_ai_advisory(self):
        r=sample();ai={"priority":"P0","priority_reason":"Potential blocker","rca_quality":"needs_revision",
                    "rca_feedback":"Missing evidence","suggested_action":"Validate scope"}
        x=review(r,TODAY,ai=ai)
        self.assertEqual(x["priority"],"P1");self.assertEqual(x["recommended"],"P0")
        self.assertIn("Recommended P0",x["reasons"]);self.assertFalse(x["sla_breach"])
        self.assertEqual(evaluation([x])["ai_reviewed"],1)
    def test_synthetic_dates(self):
        rows=generate(500,42,TODAY);self.assertEqual(rows,generate(500,42,TODAY))
        self.assertEqual(len({r["id"] for r in rows}),500)
        for r in rows:
            self.assertLessEqual(r["created"],r["accepted"]);self.assertLessEqual(r["accepted"],r["updated"])
            self.assertLessEqual(r["updated"],TODAY.isoformat())
    def test_aggregates(self):
        rs=[review(r,TODAY) for r in generate(300,42,TODAY)]; a=aggregate(rs,TODAY)
        self.assertEqual(a["open"]+a["closed"],300)
        self.assertEqual(sum(a["recorded_priority"].values()),a["open"])
        self.assertEqual(sum(t["open"] for t in a["by_team"]),a["open"])
        self.assertEqual(a["ai_reviewed"],0)
        self.assertIn("SYNTHETIC",governance(rs,"test",TODAY,{"P0":1,"P1":7,"P2":14,"P3":30}))

if __name__=="__main__": unittest.main()
