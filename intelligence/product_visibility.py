
import cv2
import numpy as np
from PIL import Image, ImageOps


def assess_product_visibility(image_path):
    """
    Estimate product visibility using foreground segmentation.

    Possible statuses:
        likely_visible
        possibly_cropped
        uncertain
        invalid_image
    """

    result = {
        "status": "uncertain",
        "issues": [],
        "suggestions": [],
        "metrics": {},
        "method": "grabcut_segmentation",
        "simulated": False
    }

    # 1. Load image
    try:
        with Image.open(image_path) as img:
            img = ImageOps.exif_transpose(img)
            image = np.array(img.convert("RGB"))

    except Exception:
        result["status"] = "invalid_image"
        result["issues"].append("invalid_image")
        return result

    height, width = image.shape[:2]

    if min(height, width) < 50:
        return result

    # 2. Resize for faster processing
    scale = min(1.0, 640 / max(height, width))

    image = cv2.resize(
        image,
        (
            max(1, int(width * scale)),
            max(1, int(height * scale))
        ),
        interpolation=cv2.INTER_AREA
    )

    height, width = image.shape[:2]

    # 3. Initialize foreground segmentation
    margin = max(1, int(min(height, width) * 0.01))

    mask = np.zeros(
        (height, width), dtype=np.uint8
    )

    rectangle = (
        margin,
        margin,
        width - 2 * margin,
        height - 2 * margin
    )

    background_model = np.zeros(
        (1, 65), dtype=np.float64
    )

    foreground_model = np.zeros(
        (1, 65), dtype=np.float64
    )

    # 4. Separate foreground and background
    try:
        cv2.grabCut(
            image,
            mask,
            rectangle,
            background_model,
            foreground_model,
            5,
            cv2.GC_INIT_WITH_RECT
        )

    except cv2.error:
        result["suggestions"].append(
            "Use a plain background and capture the product again."
        )
        return result

    foreground = np.where(
        (mask == cv2.GC_FGD) |
        (mask == cv2.GC_PR_FGD),
        255,
        0
    ).astype(np.uint8)

    # 5. Identify foreground regions
    contours, _ = cv2.findContours(
        foreground,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    if not contours:
        result["suggestions"].append(
            "The product could not be clearly separated "
            "from the background."
        )
        return result

    largest = max(
        contours, key=cv2.contourArea
    )

    area = cv2.contourArea(largest)

    area_ratio = area / (width * height)

    result["metrics"]["foreground_area_percentage"] = (
        round(area_ratio * 100, 2)
    )

    # 6. Reject unreliable segmentation estimates
    if area_ratio < 0.03 or area_ratio > 0.90:
        result["suggestions"].append(
            "Place the product against a plain background "
            "with sufficient space around it."
        )
        return result

    total_area = sum(
        cv2.contourArea(c) for c in contours
    )

    dominance = area / max(total_area, 1)

    result["metrics"]["foreground_dominance"] = (
        round(dominance, 3)
    )

    if dominance < 0.65:
        result["suggestions"].append(
            "Remove distracting objects from the background."
        )
        return result

    # 7. Measure the foreground boundaries
    x, y, w, h = cv2.boundingRect(largest)

    distances = {
        "left": x,
        "top": y,
        "right": width - (x + w),
        "bottom": height - (y + h)
    }

    result["metrics"]["boundary_distances"] = distances

    result["metrics"]["bounding_box"] = {
        "x": x,
        "y": y,
        "width": w,
        "height": h
    }

    result["metrics"]["analysis_width"] = width
    result["metrics"]["analysis_height"] = height

    # 8. Check whether foreground approaches image edges
    horizontal_limit = max(
        margin + 2, int(width * 0.03)
    )

    vertical_limit = max(
        margin + 2, int(height * 0.03)
    )

    near_edges = []

    for edge, distance in distances.items():

        limit = (
            horizontal_limit
            if edge in ("left", "right")
            else vertical_limit
        )

        if distance <= limit:
            near_edges.append(edge)

    result["metrics"]["near_edges"] = near_edges

    # 9. Return visibility assessment
    if near_edges:
        result["status"] = "possibly_cropped"

        result["issues"].append(
            "possible_incomplete_product_visibility"
        )

        result["suggestions"].append(
            "Move the camera farther away and make sure "
            "the entire product is inside the photograph."
        )

    else:
        result["status"] = "likely_visible"

    return result
