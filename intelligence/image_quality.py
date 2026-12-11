
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps


def check_image_quality(image_path):
    """
    Assess the quality of a product photograph.

    Returns:
        acceptable: Whether the image passes quality checks.
        issues: Detected quality problems.
        suggestions: Instructions for improving the photograph.
        metrics: Measured image characteristics.
        simulated: False because actual image processing is used.
    """

    result = {
        "acceptable": False,
        "issues": [],
        "suggestions": [],
        "metrics": {},
        "simulated": False
    }

    # 1. Validate and load the image
    try:
        path = Path(image_path)

        if not path.is_file():
            raise FileNotFoundError("Image file does not exist")

        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img)
            image = np.array(img.convert("RGB"))

    except Exception:
        result["issues"].append("invalid_image")
        result["suggestions"].append(
            "Please capture or upload a valid photograph."
        )
        return result

    # 2. Extract image dimensions
    height, width = image.shape[:2]

    result["metrics"]["width"] = width
    result["metrics"]["height"] = height

    if width < 500 or height < 500:
        result["issues"].append("low_resolution")
        result["suggestions"].append(
            "Capture a higher-resolution photograph."
        )

    # 3. Convert to grayscale
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)

    # 4. Detect blur using variance of Laplacian
    blur_score = float(
        cv2.Laplacian(gray, cv2.CV_64F).var()
    )

    result["metrics"]["blur_score"] = round(
        blur_score, 2
    )

    if blur_score < 100:
        result["issues"].append("blurry_image")
        result["suggestions"].append(
            "Hold the camera steady and focus on the product."
        )

    # 5. Measure overall brightness
    brightness = float(np.mean(gray))

    result["metrics"]["brightness"] = round(
        brightness, 2
    )

    # 6. Measure dark and bright pixel percentages
    dark_percentage = float(
        np.mean(gray < 40) * 100
    )

    bright_percentage = float(
        np.mean(gray > 240) * 100
    )

    result["metrics"]["dark_percentage"] = round(
        dark_percentage, 2
    )

    result["metrics"]["bright_percentage"] = round(
        bright_percentage, 2
    )

    # 7. Detect poor lighting
    if brightness < 65 or dark_percentage > 65:
        result["issues"].append("underexposed")
        result["suggestions"].append(
            "Move the product to a well-lit area."
        )

    if brightness > 215 or bright_percentage > 65:
        result["issues"].append("overexposed")
        result["suggestions"].append(
            "Avoid direct flash and excessive lighting."
        )

    # 8. Final quality decision
    result["acceptable"] = len(result["issues"]) == 0

    return result
