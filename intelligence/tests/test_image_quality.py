
import unittest
import tempfile
from pathlib import Path

import cv2
import numpy as np

from intelligence.image_quality import check_image_quality


class TestImageQuality(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def save_image(self, name, image):
        path = self.folder / name
        saved = cv2.imwrite(str(path), image)
        self.assertTrue(saved)
        return path

    def test_valid_image(self):
        rng = np.random.default_rng(42)

        image = rng.integers(
            60, 200,
            size=(800, 800),
            dtype=np.uint8
        )

        path = self.save_image("valid.png", image)
        result = check_image_quality(path)

        self.assertTrue(result["acceptable"])
        self.assertFalse(result["simulated"])

    def test_blurry_image(self):
        image = np.full(
            (800, 800), 120, dtype=np.uint8
        )

        path = self.save_image("blurry.png", image)
        result = check_image_quality(path)

        self.assertFalse(result["acceptable"])
        self.assertIn("blurry_image", result["issues"])

    def test_dark_image(self):
        image = np.full(
            (800, 800), 20, dtype=np.uint8
        )

        path = self.save_image("dark.png", image)
        result = check_image_quality(path)

        self.assertIn("underexposed", result["issues"])

    def test_overexposed_image(self):
        image = np.full(
            (800, 800), 250, dtype=np.uint8
        )

        path = self.save_image("bright.png", image)
        result = check_image_quality(path)

        self.assertIn("overexposed", result["issues"])

    def test_low_resolution(self):
        image = np.full(
            (200, 200), 120, dtype=np.uint8
        )

        path = self.save_image("small.png", image)
        result = check_image_quality(path)

        self.assertIn("low_resolution", result["issues"])

    def test_missing_image(self):
        result = check_image_quality(
            self.folder / "missing.png"
        )

        self.assertFalse(result["acceptable"])
        self.assertIn("invalid_image", result["issues"])

    def test_corrupted_image(self):
        path = self.folder / "corrupted.jpg"
        path.write_bytes(b"not a valid image")

        result = check_image_quality(path)

        self.assertFalse(result["acceptable"])
        self.assertIn("invalid_image", result["issues"])


if __name__ == "__main__":
    unittest.main()
