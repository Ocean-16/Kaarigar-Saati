
import unittest
import tempfile
from pathlib import Path

import cv2
import numpy as np

from intelligence.product_visibility import (
    assess_product_visibility
)


class TestProductVisibility(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def save_image(self, name, image):
        path = self.folder / name
        self.assertTrue(
            cv2.imwrite(str(path), image)
        )
        return path

    def test_visible_product(self):

        image = np.full(
            (600, 600, 3), 230, dtype=np.uint8
        )

        cv2.rectangle(
            image,
            (200, 150),
            (400, 450),
            (30, 80, 160),
            -1
        )

        path = self.save_image(
            "visible.png", image
        )

        result = assess_product_visibility(path)

        self.assertEqual(
            result["status"],
            "likely_visible"
        )

    def test_cropped_product(self):

        image = np.full(
            (600, 600, 3), 230, dtype=np.uint8
        )

        cv2.rectangle(
            image,
            (0, 150),
            (250, 450),
            (30, 80, 160),
            -1
        )

        path = self.save_image(
            "cropped.png", image
        )

        result = assess_product_visibility(path)

        self.assertEqual(
            result["status"],
            "possibly_cropped"
        )

    def test_empty_background(self):

        image = np.full(
            (600, 600, 3), 180, dtype=np.uint8
        )

        path = self.save_image(
            "empty.png", image
        )

        result = assess_product_visibility(path)

        self.assertEqual(
            result["status"],
            "uncertain"
        )

    def test_invalid_image(self):

        result = assess_product_visibility(
            self.folder / "missing.jpg"
        )

        self.assertEqual(
            result["status"],
            "invalid_image"
        )


if __name__ == "__main__":
    unittest.main()
