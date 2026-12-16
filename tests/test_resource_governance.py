import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import server
from si_core import resources, storage


class ResourceGovernanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = storage.DB_PATH
        storage.DB_PATH = Path(self.tmp.name) / "test_si.db"
        storage.init_db()

    def tearDown(self):
        storage.DB_PATH = self.old_db
        self.tmp.cleanup()

    def test_ollama_concurrency_limit_serializes_heavy_local_calls(self):
        active_peaks = []
        current = 0
        lock = threading.Lock()

        def worker():
            nonlocal current
            with resources.acquire_provider_slot("ollama", timeout_sec=3.0):
                with lock:
                    current += 1
                    active_peaks.append(current)
                time.sleep(0.08)
                with lock:
                    current -= 1

        threads = [threading.Thread(target=worker) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=4.0)

        self.assertEqual(len(active_peaks), 3)
        self.assertEqual(max(active_peaks), 1)

    def test_ram_and_vram_pressure_detection_for_4gb_rtx2050_budget(self):
        low_vram_snap = {
            "gpu": {"name": "RTX 2050", "vram_used_mb": 3600, "vram_total_mb": 4096},
            "loaded_models": [],
        }
        with patch("psutil.virtual_memory", return_value=SimpleNamespace(available=1.0 * (1024**3), total=16 * (1024**3), percent=93.8)):
            cap = resources.check_local_model_capacity("qwen3:8b", connectivity_snapshot=low_vram_snap)
            self.assertEqual(cap["ram_pressure"], "critical")
            self.assertEqual(cap["vram_pressure"], "tight")
            self.assertFalse(cap["allow_heavy_local_model"])
            self.assertTrue(cap["recommended_cpu_only_or_compact"])

        with patch("psutil.virtual_memory", return_value=SimpleNamespace(available=8.5 * (1024**3), total=16 * (1024**3), percent=46.9)):
            healthy = resources.check_local_model_capacity(
                "qwen3:4b",
                connectivity_snapshot={"gpu": {"vram_used_mb": 1200, "vram_total_mb": 4096}, "loaded_models": ["qwen3:4b"]},
            )
            self.assertEqual(healthy["ram_pressure"], "normal")
            self.assertTrue(healthy["allow_heavy_local_model"])
            self.assertTrue(healthy["already_loaded"])

    def test_resources_endpoint_and_bounded_pools(self):
        self.assertEqual(resources.CHAT_POOL._max_workers, resources.CHAT_MAX_WORKERS)
        self.assertEqual(resources.BACKGROUND_POOL._max_workers, resources.BG_MAX_WORKERS)
        self.assertEqual(resources.TOOL_POOL._max_workers, resources.TOOL_MAX_WORKERS)

        client = TestClient(server.app)
        tok = server.get_local_api_token()
        r = client.get("/api/resources", headers={"X-SI-Token": tok})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["pool_limits"]["ollama_max_concurrent"], 1)
        self.assertIn("capacity", body)


import tempfile

if __name__ == "__main__":
    unittest.main()
