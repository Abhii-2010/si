import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

import server
from si_core import agent, connectivity, planner, providers, router, safety, storage, telemetry, verifier


class PlannerFailoverAndVerifierTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_db = storage.DB_PATH
        self._orig_shots = storage.SCREENSHOTS_DIR
        self._orig_base = tools_base = storage.BASE_DIR
        storage.DB_PATH = Path(self._tmp.name) / "test_p45.db"
        storage.SCREENSHOTS_DIR = Path(self._tmp.name) / "shots"
        storage.init_db()
        safety.clear_emergency_stop()
        self.client = TestClient(server.app)
        self.headers = {"X-SI-Token": server.get_local_api_token()}

    def tearDown(self):
        connectivity.set_test_overrides(None, None, None)
        safety.clear_emergency_stop()
        storage.DB_PATH = self._orig_db
        storage.SCREENSHOTS_DIR = self._orig_shots
        self._tmp.cleanup()

    def test_online_gemini_and_offline_ollama_plans(self):
        connectivity.set_test_overrides(internet_online=True, gemini_available=True, ollama_online=True)
        conn_on = connectivity.get_connectivity_status(force=True)
        plan_on = router.build_execution_plan("Summarize microservice patterns", conn_status=conn_on)
        self.assertEqual(plan_on["targets"][0]["provider"], "gemini")

        connectivity.set_test_overrides(internet_online=False, gemini_available=False, ollama_online=True)
        conn_off = connectivity.get_connectivity_status(force=True)
        plan_off = router.build_execution_plan("Summarize microservice patterns", conn_status=conn_off)
        self.assertEqual(plan_off["targets"][0]["provider"], "ollama")
        self.assertTrue(all(t["provider"] != "gemini" for t in plan_off["targets"]))

    def test_provider_failover_and_telemetry_recording(self):
        connectivity.set_test_overrides(internet_online=True, gemini_available=True, ollama_online=True)
        connectivity.get_connectivity_status(force=True)

        class FailingGemini:
            def __init__(self, *args, **kwargs):
                pass

            def generate_stream(self, **kwargs):
                raise RuntimeError("Simulated 503 outage")
                yield {}

        class WorkingOllama:
            def __init__(self, *args, **kwargs):
                pass

            def generate_stream(self, **kwargs):
                yield {"type": "delta", "text": "Handled offline."}
                yield {
                    "type": "response",
                    "resp": providers.ProviderResponse(
                        text="Handled offline.",
                        tool_calls=[],
                        raw_assistant_message={"role": "assistant", "content": "Handled offline."},
                        provider="ollama",
                        model="si-operator:latest",
                        latency_ms=120,
                        ttft_ms=40,
                        input_tokens=20,
                        output_tokens=5,
                    ),
                }

        with mock.patch("si_core.providers.GeminiProvider", FailingGemini), mock.patch(
            "si_core.providers.OpenAICompatibleProvider", WorkingOllama
        ), mock.patch("si_core.connectivity.refresh_network_fast", side_effect=lambda **k: connectivity.get_connectivity_status()):
            res = agent.process_command("Compare SQL vs NoSQL databases carefully", session_id="t_failover")

        self.assertEqual(res["status"], "success")
        self.assertEqual(res["provider"], "ollama")
        self.assertIn("plan", res)
        self.assertEqual(res["plan"]["status"], "completed")
        self.assertIn("fallback_from", res["telemetry"])
        self.assertTrue(res["telemetry"]["fallback_from"].startswith("gemini:"))

        summary = telemetry.get_telemetry_summary()
        self.assertGreaterEqual(summary["fallback_events"], 1)

        # Persisted plan checkpoint retrievable via API
        r_plan = self.client.get(f"/api/plans/{res['job_id']}", headers=self.headers)
        self.assertEqual(r_plan.status_code, 200)
        self.assertEqual(r_plan.json()["plan"]["status"], "completed")

    def test_task_cancellation_and_checkpoint(self):
        p = planner.build_initial_plan(
            prompt="Long build workflow",
            intent="coding",
            privacy_level="normal",
            job_id="job_cancel_1",
        )
        step = p.add_or_update_tool_step(
            step_id="s1",
            tool_name="run_terminal_command",
            description="Run build",
            state="running",
        )
        self.assertEqual(step.state, "running")
        safety.trigger_emergency_stop()
        self.assertTrue(safety.is_aborted("job_cancel_1"))
        cancelled = p.mark_cancelled()
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(p.get_step("s_prepare").state, "completed")
        self.assertEqual(p.get_step("s1").state, "cancelled")
        loaded = storage.get_plan_by_job("job_cancel_1")
        self.assertEqual(loaded["status"], "cancelled")

    def test_tool_post_action_verification(self):
        # 1. File write verification (exists + content match, and detects missing file)
        test_file = Path(self._tmp.name) / "hello.txt"
        write_res = {"ok": True, "path": str(test_file), "bytes": 5}
        self.assertFalse(verifier.verify_tool_outcome("fs_write", {"path": str(test_file), "content": "hello"}, write_res)["verified"])
        test_file.write_text("hello", encoding="utf-8")
        v_write = verifier.verify_tool_outcome("fs_write", {"path": str(test_file), "content": "hello"}, write_res)
        self.assertTrue(v_write["verified"], v_write)

        # 2. File move verification (src gone, dst exists)
        dst_file = Path(self._tmp.name) / "moved.txt"
        test_file.rename(dst_file)
        v_move = verifier.verify_tool_outcome(
            "fs_copy_or_move",
            {"src": str(test_file), "dst": str(dst_file), "mode": "move"},
            {"ok": True, "mode": "move", "src": str(test_file), "dst": str(dst_file)},
        )
        self.assertTrue(v_move["verified"], v_move)

        # 3. Launch app verification against current Python PID (process alive)
        v_app = verifier.verify_tool_outcome(
            "launch_app",
            {"app_name_or_path": "python"},
            {"ok": True, "launched": "python", "pid": os.getpid()},
        )
        self.assertTrue(v_app["verified"], v_app)

        # 4. Model switch verification
        prev_env = os.getenv("SI_MODEL", "auto")
        try:
            sw_res = router.switch_active_model("auto")
            v_sw = verifier.verify_tool_outcome("switch_model", {"model_name": "auto"}, sw_res)
            self.assertTrue(v_sw["verified"], v_sw)
        finally:
            os.environ["SI_MODEL"] = prev_env

        # 5. Browser verification checks URL + extracted content + saved screenshot
        storage.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        shot = storage.SCREENSHOTS_DIR / "browser_verify_test.png"
        shot.write_bytes(b"PNG")
        v_br = verifier.verify_tool_outcome(
            "browser_automate",
            {"url": "https://example.com"},
            {"ok": True, "url": "https://example.com/", "title": "Example Domain", "content": "Hello", "screenshot_url": "/api/screenshots/browser_verify_test.png"},
        )
        self.assertTrue(v_br["verified"], v_br)
        self.assertIn("screenshot_saved", v_br["checks"])


if __name__ == "__main__":
    unittest.main()
