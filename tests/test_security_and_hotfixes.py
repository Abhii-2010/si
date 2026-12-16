import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

import server
from si_core import router, safety, storage, tools_web


class SecurityAndHotfixTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_db = storage.DB_PATH
        storage.DB_PATH = Path(self._tmp.name) / "test_si.db"
        storage.init_db()
        self.client = TestClient(server.app)
        self.token = server.get_local_api_token()
        self.headers = {"X-SI-Token": self.token}

    def tearDown(self):
        storage.DB_PATH = self._orig_db
        self._tmp.cleanup()

    def test_start_si_bat_pushd_popd_balanced(self):
        bat = (Path(__file__).resolve().parent.parent / "start_si.bat").read_text(encoding="utf-8")
        if_idx = bat.find('if not exist "frontend\\dist\\index.html"')
        pushd_idx = bat.find("pushd frontend")
        popd_idx = bat.find("popd")
        self.assertGreater(pushd_idx, if_idx)
        self.assertGreater(popd_idx, pushd_idx)
        self.assertFalse(bat.strip().endswith("pushd frontend"))

    def test_router_classify_route_and_jobs_endpoint(self):
        res = router.classify_route("check my cpu status")
        self.assertIn(res["tier"], {"local_op", "simple", "coding", "reasoning", "vision", "app_launch"})
        with mock.patch("si_core.agent.process_command", return_value={"status": "success", "response": "ok", "actions": []}):
            r = self.client.post("/api/jobs", json={"prompt": "list files"}, headers=self.headers)
            self.assertEqual(r.status_code, 200)
            body = r.json()
            self.assertEqual(body["status"], "queued")
            job_id = body["job"]["id"]
            r2 = self.client.post(f"/api/jobs/{job_id}/retry", headers=self.headers)
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r2.json()["job"]["retry_count"], 1)

    def test_reconcile_interrupted_jobs(self):
        job = storage.create_job(title="orphan test", prompt="hello", route_tier="simple")
        storage.update_job(job["id"], status="running")
        count = storage.reconcile_interrupted_jobs()
        self.assertGreaterEqual(count, 1)
        updated = storage.get_job(job["id"])
        self.assertEqual(updated["status"], "interrupted")
        self.assertIn("restart", updated["error_text"].lower())

    def test_full_approval_never_bypasses_destructive_or_external_gates(self):
        prev_full = safety.is_full_approval_enabled()
        prev_armed = safety.is_pc_control_armed()
        try:
            safety.set_pc_control_armed(True)
            safety.set_full_approval(True)
            for tool_name, args in [
                ("laptop_control", {"action": "shutdown_laptop"}),
                ("laptop_control", {"action": "restart_laptop"}),
                ("fs_delete", {"path": r"C:\Users\abhim\OneDrive\Documents\SI\temp_note.txt"}),
                ("run_terminal_command", {"command": "Remove-Item -Recurse foo"}),
                ("run_terminal_command", {"command": "git push origin main --force"}),
                ("browser_automate", {"url": "https://example.com", "steps_json": json.dumps([{"action": "click", "selector": "#buy now"}])}),
            ]:
                decision, _ = safety.assess_tool_call(tool_name, args)
                self.assertEqual(decision, "require_approval", f"Expected require_approval for {tool_name}: {args}")
            # Safe non-destructive op allowed in full_approval
            self.assertEqual(safety.assess_tool_call("run_terminal_command", {"command": "python --version"})[0], "allow")
        finally:
            safety.set_full_approval(prev_full)
            safety.set_pc_control_armed(prev_armed)

    def test_protected_paths_extended(self):
        base = storage.BASE_DIR
        for p in [
            base / ".env",
            base / ".git" / "config",
            base / "si_data" / "si_memory.db",
            base / "secret.pem",
            Path(r"C:\Windows\System32\drivers\etc\hosts"),
        ]:
            self.assertTrue(safety.is_protected_path(p), f"Should protect {p}")

    def test_api_authentication_and_csrf_origin_guard(self):
        # Missing token rejected on mutating and sensitive read endpoints
        self.assertEqual(self.client.post("/api/chat", json={"prompt": "hi"}).status_code, 401)
        self.assertEqual(self.client.get("/api/memories").status_code, 401)
        self.assertEqual(self.client.post("/api/control/arm", json={"armed": True}).status_code, 401)

        # Untrusted cross-origin or Sec-Fetch-Site rejected even with token
        r_origin = self.client.post(
            "/api/chat",
            json={"prompt": "hi"},
            headers={**self.headers, "Origin": "https://evil.example"},
        )
        self.assertEqual(r_origin.status_code, 403)

        r_csrf = self.client.get("/api/auth/session", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r_csrf.status_code, 403)

        # Public status works & allowed origin auth session returns token
        self.assertEqual(self.client.get("/api/status").status_code, 200)
        r_ok = self.client.get("/api/auth/session", headers={"Origin": "http://localhost:8000"})
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json()["token"], self.token)

        # Served SPA injects local API token cleanly with no-store cache control
        r_html = self.client.get("/")
        self.assertEqual(r_html.status_code, 200)
        self.assertIn(f'<meta name="si-api-token" content="{self.token}"', r_html.text)
        self.assertEqual(r_html.headers.get("cache-control"), "no-store")

    def test_browser_automate_ssrf_blocked(self):
        for bad_url in [
            "http://127.0.0.1:8000/api/status",
            "http://localhost:11434/api/tags",
            "http://169.254.169.254/latest/meta-data/",
            "http://192.168.1.1/",
        ]:
            res = tools_web.browser_automate(bad_url)
            self.assertFalse(res["ok"])
            self.assertTrue(res.get("blocked"), res)

        res_step = tools_web.browser_automate(
            "https://example.com",
            steps_json=json.dumps([{"action": "goto", "value": "http://127.0.0.1:8000/api/config"}]),
        )
        self.assertFalse(res_step["ok"])
        self.assertTrue(res_step.get("blocked"), res_step)


if __name__ == "__main__":
    unittest.main()
