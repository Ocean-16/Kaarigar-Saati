
from pathlib import Path
import json

from intelligence.product_analyser import analyse_product


IMAGE_FOLDER = Path(__file__).parent / "sample_images"

images = sorted(
    path for path in IMAGE_FOLDER.iterdir()
    if path.is_file()
    and path.suffix.lower() in {
        ".jpg", ".jpeg", ".png", ".webp"
    }
)

print("=" * 60)
print("KARIGARI SAATI - COMBINED PRODUCT ANALYSIS")
print("=" * 60)

vision_calls = 0
total_latency = 0

for index, image in enumerate(images, start=1):

    print(f"\nTEST {index}/{len(images)}")
    print("Image:", image.name, flush=True)

    result = analyse_product(image)

    print("Status:", result["status"])
    print("Success:", result["success"])
    print("Issues:", result["issues"])
    print("Suggestions:", result["suggestions"])
    print("Vision executed:", result["vision_executed"])
    print("Latency:", result["latency_seconds"])
    print("Ready for listing:", result["ready_for_listing"])

    if result["product_data"]:

        print("\nPRODUCT DATA:")

        print(json.dumps(
            result["product_data"],
            indent=4,
            ensure_ascii=False
        ))

    if result["questions_for_artisan"]:

        print("\nCONFIRMATION QUESTIONS:")

        for question in result["questions_for_artisan"]:
            print("-", question)

    vision_calls += int(result["vision_executed"])

    total_latency += result["latency_seconds"]

    print("-" * 60)

print("\nEVALUATION SUMMARY")
print("Total images:", len(images))
print("Vision calls:", vision_calls)
print("Vision calls avoided:", len(images) - vision_calls)

if images:

    print(
        "Average latency:",
        round(total_latency / len(images), 2),
        "seconds"
    )

print("EVALUATION COMPLETED")
