import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

import server
from si_core import connectivity, privacy, router, storage, telemetry


class TelemetryAndPrivacyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_db = storage.DB_PATH
        storage.DB_PATH = Path(self._tmp.name) / "test_tel.db"
        storage.init_db()
        self.client = TestClient(server.app)
        self.headers = {"X-SI-Token": server.get_local_api_token()}

    def tearDown(self):
        connectivity.set_test_overrides(None, None, None)
        storage.DB_PATH = self._orig_db
        self._tmp.cleanup()

    def test_telemetry_never_fabricates_tokens(self):
        # Record a call without usage tokens (None) -> must remain None
        row = telemetry.record_provider_call(
            job_id="j1",
            provider="gemini",
            model="gemini-3.5-flash-lite",
            intent="simple",
            latency_ms=420,
            ttft_ms=190,
            input_tokens=None,
            output_tokens=None,
            success=True,
        )
        self.assertIsNone(row["input_tokens"])
        self.assertIsNone(row["output_tokens"])
        self.assertIsNone(row["estimated_cost_usd"])

        # Local Ollama reports 0.0 USD cost; known rate reports exact math
        ol_row = telemetry.record_provider_call(
            job_id="j2",
            provider="ollama",
            model="si-operator:latest",
            intent="local_op",
            latency_ms=900,
            ttft_ms=250,
            input_tokens=100,
            output_tokens=50,
            fallback_from="gemini:gemini-3.5-flash-lite",
            success=True,
        )
        self.assertEqual(ol_row["estimated_cost_usd"], 0.0)
        summary = telemetry.get_telemetry_summary()
        self.assertEqual(summary["total_calls"], 2)
        self.assertEqual(summary["fallback_events"], 1)
        self.assertEqual(summary["total_reported_input_tokens"], 100)
        self.assertEqual(summary["total_reported_output_tokens"], 50)

        r = self.client.get("/api/intelligence/telemetry", headers=self.headers)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["total_calls"], 2)

    def test_privacy_classification_blocks_cloud_for_secrets_and_local_only(self):
        connectivity.set_test_overrides(internet_online=True, gemini_available=True, ollama_online=True)
        conn_both = connectivity.get_connectivity_status(force=True)

        # Secret API key inside prompt -> MUST be local_only and NEVER contain gemini target
        plan_secret = router.build_execution_plan(
            "Verify key AIzaSyD_FakeSecretToken12345678901234",
            preferred_model="gemini-3.5-flash",
            conn_status=conn_both,
        )
        self.assertEqual(plan_secret["privacy"]["classification"], "local_only")
        self.assertFalse(plan_secret["privacy"]["cloud_allowed"])
        self.assertTrue(all(t["provider"] != "gemini" for t in plan_secret["targets"]))
        self.assertIn("local", plan_secret["routing_explanation"].lower())

        # Sensitive data under default 'strict' policy stays local; if Ollama offline -> no cloud leak
        connectivity.set_test_overrides(internet_online=True, gemini_available=True, ollama_online=False)
        conn_no_ol = connectivity.get_connectivity_status(force=True)
        plan_sens = router.build_execution_plan("Here is my passport number AB12345", conn_status=conn_no_ol)
        self.assertEqual(plan_sens["privacy"]["classification"], "sensitive")
        self.assertEqual(plan_sens["targets"], [])

        # General public query routes to Gemini when online
        plan_pub = router.build_execution_plan("What is photosynthesis?", conn_status=conn_both)
        self.assertEqual(plan_pub["privacy"]["classification"], "public")
        self.assertEqual(plan_pub["targets"][0]["provider"], "gemini")


if __name__ == "__main__":
    unittest.main()
