
import time

from intelligence.image_quality import check_image_quality
from intelligence.vision_engine import analyse_product_image


def analyse_product(image_path):
    """
    Combined product intelligence pipeline.

    Performs image quality assessment before expensive
    vision inference and preserves uncertain attributes.
    """

    start_time = time.perf_counter()

    result = {
        "success": False,
        "status": "pending",
        "quality": None,
        "vision": None,
        "product_data": None,
        "issues": [],
        "suggestions": [],
        "questions_for_artisan": [],
        "requires_confirmation": True,
        "ready_for_listing": False,
        "vision_executed": False,
        "simulated": False,
        "latency_seconds": None
    }

    try:

        # 1. Perform basic image quality assessment
        quality = check_image_quality(image_path)

        result["quality"] = quality

        result["issues"].extend(
            quality.get("issues", [])
        )

        result["suggestions"].extend(
            quality.get("suggestions", [])
        )

        # 2. Avoid AI inference on poor-quality photographs
        if not quality["acceptable"]:

            result["status"] = "retake_required"

            return result

        # 3. Execute semantic product analysis
        result["vision_executed"] = True

        vision = analyse_product_image(image_path)

        result["vision"] = vision

        if not vision["success"]:

            result["status"] = "vision_unavailable"

            result["issues"].append(
                "vision_analysis_failed"
            )

            result["suggestions"].append(
                "Please retry product analysis or "
                "provide the product details manually."
            )

            return result

        analysis = vision["analysis"]

        # 4. Assess semantic visibility
        visibility = analysis.get(
            "visibility", "uncertain"
        )

        if visibility in {
            "possibly_cropped",
            "partially_obstructed"
        }:

            result["status"] = "retake_recommended"

            result["issues"].append(
                "possible_incomplete_visibility"
            )

            result["suggestions"].append(
                "Make sure the entire product is visible "
                "and nothing is covering it."
            )

            return result

        if visibility != "fully_visible":

            result["issues"].append(
                "visibility_uncertain"
            )

        # 5. Extract tentative product information
        result["product_data"] = {
            "name": analysis.get("product_name"),
            "category": analysis.get("category"),
            "subcategory": analysis.get("subcategory"),
            "colors": analysis.get("colors", []),
            "material": None,
            "material_candidate": analysis.get(
                "visible_material"
            ),
            "material_certainty": analysis.get(
                "material_certainty", "unknown"
            ),
            "shape": analysis.get("shape"),
            "pattern": analysis.get("pattern"),
            "texture": analysis.get("texture"),
            "description": analysis.get("description"),
            "visible_features": analysis.get(
                "visible_features", []
            ),
            "dimensions": None,
            "handmade": None,
            "price": None,
            "quantity": None,
            "image_path": str(image_path),
            "verified": False
        }

        # 6. Build essential confirmation questions
        questions = []

        if result["product_data"]["name"]:
            questions.append(
                "Is this product correctly identified?"
            )
        else:
            questions.append(
                "What is the name of this product?"
            )

        questions.append(
            "Is the entire product visible in "
            "the photograph?"
        )

        material = result["product_data"][
            "material_candidate"
        ]

        if material:
            questions.append(
                f"Is the product made from {material}?"
            )
        else:
            questions.append(
                "What material is this product made from?"
            )

        questions.append(
            "What are the product's actual dimensions?"
        )

        questions.append(
            "Is this product handmade?"
        )

        model_questions = analysis.get(
            "questions_for_artisan", []
        )

        if isinstance(model_questions, list):

            questions.extend(
                question
                for question in model_questions
                if isinstance(question, str)
                and question.strip()
            )

        result["questions_for_artisan"] = list(
            dict.fromkeys(questions)
        )

        # 7. Mark analysis as provisional
        result["success"] = True

        result["status"] = (
            "awaiting_artisan_confirmation"
        )

        return result

    except Exception as exc:

        result["status"] = "analysis_error"

        result["issues"].append(
            "unexpected_analysis_error"
        )

        result["error"] = str(exc)

        return result

    finally:

        result["latency_seconds"] = round(
            time.perf_counter() - start_time, 3
        )
