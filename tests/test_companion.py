import asyncio
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from autopilot.app import create_app, private_ticket
from autopilot.models import Plan
from autopilot.providers import private_url


ORIGIN = "http://127.0.0.1:8788"


class CompanionTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.app = create_app(self.root)
        self.client = TestClient(self.app, base_url=ORIGIN, headers={"Origin": ORIGIN})
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def login(self):
        response = self.client.post("/api/session", json={"ticket": private_ticket(self.root)})
        self.assertEqual(response.status_code, 200)
        self.assertIn("HttpOnly", response.headers["set-cookie"])

    def plan(self, prompt, **options):
        result = self.client.post("/api/tasks", json={"prompt": prompt, **options})
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def run_plan(self, entry, expected="completed"):
        url = f"/api/tasks/{entry['id']}"
        response = self.client.post(url + "/approve", json={"digest": entry["digest"]})
        self.assertEqual(response.status_code, 200, response.text)
        return self.wait_for_state(entry["id"], expected)

    def wait_for_state(self, identifier, expected):
        url = f"/api/tasks/{identifier}"
        for _ in range(150):
            task = self.client.get(url).json()
            if task["state"] in {"completed", "stopped", "failed"}:
                self.assertEqual(task["state"], expected, task)
                return task
            time.sleep(0.04)
        self.fail("Task did not finish")

    def test_auth_origin_host_and_digests(self):
        self.assertEqual(self.client.get("/api/overview").status_code, 401)
        self.assertEqual(self.client.post("/api/session", json={"ticket": "a" * 64}).status_code, 401)
        self.login()
        self.assertEqual(self.client.get("/api/overview", headers={"Host": "localhost:8788"}).status_code, 403)
        self.assertEqual(self.client.post("/api/tasks", json={"prompt": "Check computer"},
                                          headers={"Origin": "https://example.org"}).status_code, 403)
        self.assertEqual(self.client.post("/api/tasks", json={"prompt": "Organize Inbox", "mode": "observe"}).status_code, 422)
        entry = self.plan("Run the subnet exercise", mode="observe")
        self.assertEqual(self.client.post(f"/api/tasks/{entry['id']}/approve", json={"digest": "a" * 64}).status_code, 422)
        task = self.run_plan(entry)
        evidence = [event["details"] for event in task["events"] if event["type"] == "verified"]
        self.assertEqual(evidence[0]["output"], "192.168.10.0/24")
        with self.client.websocket_connect(f"ws://127.0.0.1:8788/stream/{entry['id']}") as web_socket:
            message = web_socket.receive_json()
            self.assertEqual(message["state"], "completed")
            self.assertTrue(any(event["type"] == "verified" for event in message["events"]))

    def test_workflow_replay_and_notes(self):
        self.login()
        task = self.run_plan(self.plan("Run the calculator"))
        workflow = self.client.post("/api/workflows", json={"task_id": task["id"], "name": "Equation"}).json()
        path = f"/api/workflows/{workflow['id']}"
        self.assertEqual(self.client.post(path + "/run", json={"trusted": True}).status_code, 422)
        self.assertTrue(self.client.put(path, json={"name": "Equation", "order": [0], "trusted": True}).json()["trusted"])
        rerun = self.client.post(path + "/run", json={"trusted": True}).json()
        self.wait_for_state(rerun["id"], "completed")
        note = self.client.post("/api/notes", json={"title": "Lab", "text": "Network deadline on Friday"}).json()
        self.client.put("/api/notes/" + note["id"], json={"title": "Lab", "text": "Network deadline on Monday"})
        self.assertEqual(self.client.get("/api/notes?q=MONDAY").json()[0]["id"], note["id"])
        self.client.delete("/api/notes/" + note["id"])
        self.assertEqual(self.client.get("/api/notes").json(), [])

    def test_inbox_collision_and_safe_undo(self):
        self.login()
        inbox = self.root / "workspace" / "Inbox"
        (inbox / "Documents").mkdir()
        (inbox / "Documents" / "notes.txt").write_text("existing", encoding="utf-8")
        (inbox / "notes.txt").write_text("study", encoding="utf-8")
        (inbox / "copy.txt").write_text("study", encoding="utf-8")
        task = self.run_plan(self.plan("Organize Inbox and find duplicates"))
        self.assertEqual((inbox / "Documents" / "notes.txt").read_text(), "existing")
        self.assertEqual((inbox / "Documents" / "notes-2.txt").read_text(), "study")
        verified = [e["details"] for e in task["events"] if e["type"] == "verified"]
        self.assertEqual(verified[0]["duplicates"], [["copy.txt", "notes.txt"]])
        (inbox / "Documents" / "notes-2.txt").write_text("edited", encoding="utf-8")
        undo = self.client.post(f"/api/tasks/{task['id']}/undo", json={})
        self.assertEqual(undo.status_code, 200)
        self.assertEqual((inbox / "copy.txt").read_text(), "study")
        self.assertEqual((inbox / "Documents" / "notes-2.txt").read_text(), "edited")

    def test_attached_document_never_calls_gateway(self):
        self.login()
        response = self.client.post("/api/attachment", headers={"x-filename": "lab.md"}, content=b"# Networking\n- DHCP basics")
        self.assertEqual(response.status_code, 200)
        with patch.object(self.app.state.engine.gateway, "request", side_effect=AssertionError("Unexpected model request")):
            task = self.run_plan(self.plan("Review my manual", attachment=response.json()["id"], use_cloud=True))
        result = next(event["details"] for event in task["events"] if event["type"] == "verified")
        self.assertEqual(result["outline"], ["# Networking", "- DHCP basics"])

    def test_credentials_never_return_in_http(self):
        self.login()
        test_key = "example-fixture-value"
        result = self.client.put("/api/providers/groq", json={"model": "fixture", "api_key": test_key})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertNotIn(test_key, result.text)
        self.assertEqual(self.app.state.engine.gateway.key("groq"), test_key)
        if os.name == "nt":
            self.assertNotIn(test_key.encode(), (self.root / "autopilot.sqlite3").read_bytes())
        self.assertEqual(self.client.post("/api/tasks", json={"prompt": "Check computer", "provider": "groq"}).status_code, 422)

    def test_allowlists(self):
        self.assertEqual(private_url("http://localhost:11437/v1/"), "http://127.0.0.1:11437/v1")
        for url in ("http://example.org/v1", "http://127.0.0.1@evil.invalid:80/v1", "http://127.0.0.1:80/internal"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                private_url(url)
        for step in (
            {"tool": "execute_shell", "script": "unknown"},
            {"tool": "clone_repository", "repository": "file:///Windows"},
            {"tool": "clone_repository", "repository": "https://github.com@bad.invalid/u/repo"},
        ):
            with self.subTest(step=step), self.assertRaises(ValueError):
                Plan.model_validate({"title": "Unsafe input", "steps": [step]})

    def test_emergency_stop_cancels_in_flight_tool(self):
        self.login()

        async def controlled_tool(*args):
            await asyncio.sleep(30)
            raise AssertionError("Cancelled tool reached its postcondition")

        with patch("autopilot.engine.actions.execute", side_effect=controlled_tool):
            task = self.plan("Run the subnet exercise")
            path = f"/api/tasks/{task['id']}"
            self.client.post(path + "/approve", json={"digest": task["digest"]})
            with self.client.websocket_connect(f"ws://127.0.0.1:8788/stream/{task['id']}") as websocket:
                observed = False
                for _ in range(4):
                    if any(event["type"] == "step" for event in websocket.receive_json()["events"]):
                        observed = True
                        break
                self.assertTrue(observed)
            self.assertEqual(self.client.post(path + "/control", json={"action": "stop"}).status_code, 200)
            stopped = self.wait_for_state(task["id"], "stopped")
        self.assertFalse(any(event["type"] == "verified" for event in stopped["events"]))


if __name__ == "__main__":
    unittest.main()
