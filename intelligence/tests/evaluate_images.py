
from pathlib import Path

from intelligence.image_quality import check_image_quality
from intelligence.product_visibility import assess_product_visibility

IMAGE_FOLDER = Path(__file__).parent / "sample_images"

print("=" * 60)
print("KARIGARI SAATI - IMAGE QUALITY EVALUATION")
print("=" * 60)

images = [
    path for path in IMAGE_FOLDER.iterdir()
    if path.is_file()
    and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
]

for image in sorted(images):

    result = check_image_quality(image)
    visibility = assess_product_visibility(image)

    print(f"\nImage: {image.name}")

    print("\nIMAGE QUALITY:")
    print("Accepted:", result["acceptable"])
    print("Issues:", result["issues"])
    print("Metrics:", result["metrics"])
    print("Suggestions:", result["suggestions"])

    print("\nPRODUCT VISIBILITY:")
    print("Visibility:", visibility["status"])
    print("Visibility issues:", visibility["issues"])
    print("Visibility metrics:", visibility["metrics"])
    print("Visibility suggestions:", visibility["suggestions"])

    print("-" * 60)

print(f"\nTotal images evaluated: {len(images)}")
