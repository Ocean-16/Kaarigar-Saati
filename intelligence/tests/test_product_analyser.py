
import unittest
from unittest.mock import patch

from intelligence.product_analyser import analyse_product


class TestProductAnalyser(unittest.TestCase):

    def setUp(self):

        self.valid_quality = {
            "acceptable": True,
            "issues": [],
            "suggestions": [],
            "metrics": {},
            "simulated": False
        }

        self.valid_vision = {
            "success": True,
            "analysis": {
                "product_name": "Handwoven basket",
                "category": "Home decor",
                "subcategory": "Baskets",
                "colors": ["Brown"],
                "visible_material": "Bamboo",
                "material_certainty": "likely",
                "shape": "Circular",
                "pattern": "Woven",
                "texture": "Textured",
                "visibility": "fully_visible",
                "description": "A circular woven basket.",
                "visible_features": ["Woven surface"],
                "questions_for_artisan": [],
                "uncertain_attributes": [
                    "Exact material",
                    "Dimensions"
                ]
            }
        }

    @patch("intelligence.product_analyser.analyse_product_image")
    @patch("intelligence.product_analyser.check_image_quality")
    def test_poor_quality_skips_vision(
        self, mock_quality, mock_vision
    ):

        mock_quality.return_value = {
            "acceptable": False,
            "issues": ["blurry_image"],
            "suggestions": ["Capture again"]
        }

        result = analyse_product("sample.jpg")

        self.assertEqual(
            result["status"], "retake_required"
        )

        self.assertFalse(result["vision_executed"])
        self.assertFalse(result["ready_for_listing"])

        mock_vision.assert_not_called()

    @patch("intelligence.product_analyser.analyse_product_image")
    @patch("intelligence.product_analyser.check_image_quality")
    def test_valid_product_requires_confirmation(
        self, mock_quality, mock_vision
    ):

        mock_quality.return_value = self.valid_quality
        mock_vision.return_value = self.valid_vision

        result = analyse_product("sample.jpg")

        self.assertTrue(result["success"])

        self.assertEqual(
            result["status"],
            "awaiting_artisan_confirmation"
        )

        self.assertTrue(result["requires_confirmation"])
        self.assertFalse(result["ready_for_listing"])
        self.assertFalse(result["product_data"]["verified"])

        self.assertGreater(
            len(result["questions_for_artisan"]), 0
        )

    @patch("intelligence.product_analyser.analyse_product_image")
    @patch("intelligence.product_analyser.check_image_quality")
    def test_unverified_material_not_confirmed(
        self, mock_quality, mock_vision
    ):

        mock_quality.return_value = self.valid_quality
        mock_vision.return_value = self.valid_vision

        result = analyse_product("sample.jpg")

        self.assertIsNone(
            result["product_data"]["material"]
        )

        self.assertEqual(
            result["product_data"]["material_candidate"],
            "Bamboo"
        )

        self.assertIsNone(
            result["product_data"]["handmade"]
        )

        self.assertIsNone(
            result["product_data"]["dimensions"]
        )

    @patch("intelligence.product_analyser.analyse_product_image")
    @patch("intelligence.product_analyser.check_image_quality")
    def test_cropped_product(
        self, mock_quality, mock_vision
    ):

        mock_quality.return_value = self.valid_quality

        self.valid_vision["analysis"]["visibility"] = (
            "possibly_cropped"
        )

        mock_vision.return_value = self.valid_vision

        result = analyse_product("sample.jpg")

        self.assertEqual(
            result["status"],
            "retake_recommended"
        )

        self.assertIn(
            "possible_incomplete_visibility",
            result["issues"]
        )

        self.assertFalse(result["ready_for_listing"])

    @patch("intelligence.product_analyser.analyse_product_image")
    @patch("intelligence.product_analyser.check_image_quality")
    def test_uncertain_visibility(
        self, mock_quality, mock_vision
    ):

        mock_quality.return_value = self.valid_quality

        self.valid_vision["analysis"]["visibility"] = (
            "uncertain"
        )

        mock_vision.return_value = self.valid_vision

        result = analyse_product("sample.jpg")

        self.assertIn(
            "visibility_uncertain",
            result["issues"]
        )

        self.assertTrue(result["requires_confirmation"])
        self.assertFalse(result["ready_for_listing"])

    @patch("intelligence.product_analyser.analyse_product_image")
    @patch("intelligence.product_analyser.check_image_quality")
    def test_vision_failure(
        self, mock_quality, mock_vision
    ):

        mock_quality.return_value = self.valid_quality

        mock_vision.return_value = {
            "success": False,
            "error": "Model unavailable",
            "analysis": None
        }

        result = analyse_product("sample.jpg")

        self.assertEqual(
            result["status"],
            "vision_unavailable"
        )

        self.assertFalse(result["success"])
        self.assertFalse(result["ready_for_listing"])

    @patch("intelligence.product_analyser.check_image_quality")
    def test_unexpected_error(self, mock_quality):

        mock_quality.side_effect = RuntimeError(
            "Unexpected failure"
        )

        result = analyse_product("sample.jpg")

        self.assertEqual(
            result["status"],
            "analysis_error"
        )

        self.assertFalse(result["ready_for_listing"])


if __name__ == "__main__":
    unittest.main()
