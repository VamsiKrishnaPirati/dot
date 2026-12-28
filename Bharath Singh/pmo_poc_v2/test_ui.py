"""UI integration tests. All OpenAI calls are mocked: no API costs or credentials."""
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from streamlit.testing.v1 import AppTest
import ai
import storage
from test_ai import fake_response, query
from unittest.mock import MagicMock
import json

APP=Path(__file__).resolve().parent / "app.py"

def fake_client():
    c=MagicMock()
    def respond(**kwargs):
        data=json.loads(kwargs["input"])
        if "defects" in data:
            return fake_response({"reviews":[{"id":r["id"],"priority":"P1","priority_reason":"Mock severity",
                "rca_quality":"needs_revision","rca_feedback":"Mock evidence gap","suggested_action":"Mock PMO review"} for r in data["defects"]]})
        if kwargs.get("text",{}).get("format",{}).get("name")=="pmo_tool_plan":
            return fake_response({"queries":[query()]})
        return fake_response("Mock OpenAI summary grounded in calculated data.")
    c.responses.create.side_effect=respond
    return c

def element(items,label):
    return next(x for x in items if x.label==label)

class TestUI(unittest.TestCase):
    def test_default_openai_disabled(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(storage,"DB",Path(tmp)/"test.sqlite"), patch.object(ai,"configured",return_value=False):
            at=AppTest.from_file(str(APP),default_timeout=30).run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.tabs),7)
            self.assertTrue(element(at.button,"Run OpenAI review").disabled)
    def test_ai_review_summary_chat(self):
        client=fake_client()
        service_class=ai.OpenAIService
        with tempfile.TemporaryDirectory() as tmp, patch.object(storage,"DB",Path(tmp)/"test.sqlite"), patch.object(ai,"configured",return_value=True), patch.object(ai,"OpenAIService",side_effect=lambda:service_class("gpt-4.1-mini",client)):
            at=AppTest.from_file(str(APP),default_timeout=40).run()
            self.assertFalse(at.exception)
            at.checkbox(key="api_consent").check().run()
            element(at.button,"Run OpenAI review").click().run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.session_state.run["ai"]),10)
            element(at.button,"Generate AI executive summary").click().run()
            self.assertFalse(at.exception); self.assertIn("Mock OpenAI",at.session_state.run["summary"])
            at.chat_input[0].set_value("How many open defects?").run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.session_state.chat),2)
            self.assertEqual(at.session_state.chat[1]["evidence"][0]["tool"],"metrics")
            self.assertEqual(client.responses.create.call_count,4)

if __name__=="__main__": unittest.main()
