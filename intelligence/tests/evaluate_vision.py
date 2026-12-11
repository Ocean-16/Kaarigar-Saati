
import json
from pathlib import Path

from intelligence.vision_engine import analyse_product_image
from intelligence.image_quality import check_image_quality


IMAGE_FOLDER = Path(__file__).parent / "sample_images"

SUPPORTED_FORMATS = {
    ".jpg", ".jpeg", ".png", ".webp"
}

images = sorted(
    path for path in IMAGE_FOLDER.iterdir()
    if path.is_file()
    and path.suffix.lower() in SUPPORTED_FORMATS
)

print("=" * 60)
print("KARIGARI SAATI - VISION GENERALIZATION TEST")
print("=" * 60)

successful = 0
failed = 0
total_latency = 0

for index, image in enumerate(images, start=1):

    print(f"\nTEST {index}/{len(images)}")
    print("Image:", image.name, flush=True)

    quality = check_image_quality(image)

    print("\nBASIC IMAGE QUALITY:")
    print("Accepted:", quality["acceptable"])
    print("Issues:", quality["issues"])

    result = analyse_product_image(image)

    print("\nVISION ANALYSIS:")

    print(
        json.dumps(
            result,
            indent=4,
            ensure_ascii=False
        )
    )

    if result["success"]:
        successful += 1
    else:
        failed += 1

    total_latency += result.get("latency_seconds") or 0

    print("-" * 60)

print("\n" + "=" * 60)
print("GENERALIZATION EVALUATION SUMMARY")
print("=" * 60)

print("Total images:", len(images))
print("Successful responses:", successful)
print("Failed responses:", failed)

if images:
    print(
        "Average latency:",
        round(total_latency / len(images), 2),
        "seconds"
    )

print("EVALUATION COMPLETED")
