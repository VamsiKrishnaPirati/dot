import json
import unittest
from types import SimpleNamespace
from datetime import date
from unittest.mock import MagicMock
from ai import OpenAIService, AIError, review_batch, leadership_summary
from agent import ask, execute_query
from engine import generate, review
from test_engine import sample, TODAY

def fake_response(value,status="completed"):
    return SimpleNamespace(status=status,output_text=json.dumps(value) if isinstance(value,dict) else value,
                           usage=SimpleNamespace(input_tokens=10,output_tokens=5))

def fake_service(*results):
    client=MagicMock()
    client.responses.create.side_effect=list(results)
    return OpenAIService("test-model",client),client

def valid_review():
    return {"id":"DEF-0001","priority":"P1","priority_reason":"Major issue","rca_quality":"needs_revision",
            "rca_feedback":"Add validation evidence","suggested_action":"Review RCA"}

def query(**kwargs):
    q={"tool":"metrics","status":"active","priority":"any","risk":"any","team":"","component":"","defect_id":"","limit":10}
    q.update(kwargs);return q

class TestAI(unittest.TestCase):
    def test_review_data_minimized(self):
        svc,client=fake_service(fake_response({"reviews":[valid_review()]}))
        self.assertEqual(review_batch(svc,[sample()])["DEF-0001"]["priority"],"P1")
        args=client.responses.create.call_args.kwargs
        self.assertFalse(args["store"]); self.assertTrue(args["text"]["format"]["strict"])
        self.assertNotIn("reference_priority",args["input"])
        self.assertNotIn('"priority":',args["input"])
        self.assertEqual(svc.usage["input_tokens"],10)
    def test_unknown_id(self):
        v=valid_review();v["id"]="INVALID"
        svc,_=fake_service(fake_response({"reviews":[v]}))
        with self.assertRaises(AIError):review_batch(svc,[sample()])
    def test_incomplete(self):
        svc,_=fake_service(fake_response({"reviews":[]},"incomplete"))
        with self.assertRaises(AIError):review_batch(svc,[sample()])
    def test_invalid_priority(self):
        v=valid_review();v["priority"]="P9"
        svc,_=fake_service(fake_response({"reviews":[v]}))
        with self.assertRaises(AIError):review_batch(svc,[sample()])
    def test_api_error_redaction(self):
        svc,client=fake_service()
        client.responses.create.side_effect=Exception("secret-token-that-must-not-leak")
        with self.assertRaises(AIError) as e:review_batch(svc,[sample()])
        self.assertNotIn("secret-token",str(e.exception))
    def test_query_exact(self):
        rows=[review(r,TODAY) for r in generate(100,1,TODAY)]
        q=query(tool="list_defects",risk="overdue",limit=2)
        x=execute_query(q,rows,TODAY)
        self.assertEqual(x["matched_count"],sum(r["overdue"]>0 for r in rows))
        self.assertLessEqual(len(x["records"]),2)
    def test_invalid_tool(self):
        with self.assertRaises(AIError):execute_query(query(tool="write_jira"),[],TODAY)
    def test_agent_flow(self):
        svc,client=fake_service(fake_response({"queries":[query(tool="defect_detail",defect_id="DEF-0001")]}),
                                fake_response("DEF-0001 is a review item."))
        result,evidence=ask(svc,"Why DEF-0001?",[review(sample(),TODAY)],TODAY,{"P1":7})
        self.assertIn("DEF-0001",result);self.assertEqual(evidence[0]["defect"]["id"],"DEF-0001")
        self.assertEqual(client.responses.create.call_count,2)
        self.assertIn("tool_results",client.responses.create.call_args.kwargs["input"])
    def test_summary(self):
        svc,client=fake_service(fake_response("Management summary."))
        self.assertEqual(leadership_summary(svc,{"open":5},{"P1":7}),"Management summary.")
        self.assertIn('"open": 5',client.responses.create.call_args.kwargs["input"])

if __name__=="__main__":unittest.main()
