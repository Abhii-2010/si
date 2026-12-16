import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from si_core import storage, tools_desktop, vision


class VisionAndOcrTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = storage.DB_PATH
        self.old_shots = storage.SCREENSHOTS_DIR
        storage.DB_PATH = Path(self.tmp.name) / "test_si.db"
        storage.SCREENSHOTS_DIR = Path(self.tmp.name) / "screenshots"
        storage.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        storage.init_db()

    def tearDown(self):
        storage.DB_PATH = self.old_db
        storage.SCREENSHOTS_DIR = self.old_shots
        self.tmp.cleanup()

    def test_winrt_ocr_real_extraction_and_grounding(self):
        img_path = Path(self.tmp.name) / "ocr_sample.png"
        im = Image.new("RGB", (460, 140), "white")
        draw = ImageDraw.Draw(im)
        draw.text((24, 48), "DEPLOY BUILD VERIFY", fill="black")
        im.save(img_path)

        ocr = vision.extract_screen_text(img_path)
        self.assertTrue(ocr["ok"], msg=ocr.get("error"))
        self.assertIn("BUILD", ocr["text"].upper())

        grounded = vision.ground_text_on_screen(img_path, "BUILD")
        self.assertTrue(grounded["ok"])
        self.assertGreater(grounded["matches"][0]["center"]["x"], 0)
        self.assertGreater(grounded["matches"][0]["center"]["y"], 0)

    def test_screenshot_comparison_detects_change_and_unexpected_shift(self):
        before = Path(self.tmp.name) / "before.png"
        after_small = Path(self.tmp.name) / "after_small.png"
        after_major = Path(self.tmp.name) / "after_major.png"

        im1 = Image.new("RGB", (200, 100), "white")
        im1.save(before)

        im2 = im1.copy()
        ImageDraw.Draw(im2).rectangle([10, 10, 45, 45], fill="black")
        im2.save(after_small)

        im3 = Image.new("RGB", (200, 100), "navy")
        im3.save(after_major)

        same = vision.compare_screenshots(before, before)
        self.assertTrue(same["ok"])
        self.assertFalse(same["changed"])

        small_diff = vision.compare_screenshots(before, after_small)
        self.assertTrue(small_diff["ok"])
        self.assertTrue(small_diff["changed"])
        self.assertFalse(small_diff["unexpected_major_change"])
        self.assertIsNotNone(small_diff["change_bbox"])

        major_diff = vision.compare_screenshots(before, after_major)
        self.assertTrue(major_diff["ok"])
        self.assertTrue(major_diff["changed"])
        self.assertTrue(major_diff["unexpected_major_change"])

    def test_private_screenshots_never_sent_to_cloud(self):
        # 1) Sensitive secret text detected in screen OCR blocks cloud upload under strict policy
        storage.set_preference("privacy_policy", "strict")
        ok, reason = vision.check_screenshot_cloud_permission(
            "GEMINI_API_KEY=AIzaSyFakeSecret1234567890",
            active_window="Notepad - .env",
        )
        self.assertFalse(ok)
        self.assertIn("Blocked", reason)

        # 2) local_only policy blocks all screenshot cloud uploads
        storage.set_preference("privacy_policy", "local_only")
        ok_local, reason_local = vision.check_screenshot_cloud_permission("Weather Forecast", active_window="Chrome")
        self.assertFalse(ok_local)
        self.assertIn("local_only", reason_local)

    def test_capture_screen_respects_local_only_privacy(self):
        storage.set_preference("privacy_policy", "local_only")

        class _Grab:
            size = (120, 60)
            bgra = b"\xff\xff\xff\xff" * (120 * 60)

        class _FakeMSS:
            monitors = [{}, {"left": 0, "top": 0, "width": 120, "height": 60}]

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def grab(self, _mon):
                return _Grab()

        with patch("si_core.tools_desktop.mss.mss", return_value=_FakeMSS()), patch(
            "si_core.vision._run_winrt_ocr",
            return_value={"ok": True, "language": "en-US", "text": "Offline Status Ready", "lines": []},
        ):
            res = tools_desktop.capture_screen(question="What is on screen?")
            self.assertTrue(res["ok"])
            self.assertFalse(res["vision_cloud_used"])
            self.assertFalse(res["cloud_permitted"])
            self.assertIn("LOCAL OFFLINE OCR ONLY", res["vision_analysis"])
            self.assertIn("Offline Status Ready", res["ocr_text"])


if __name__ == "__main__":
    unittest.main()
