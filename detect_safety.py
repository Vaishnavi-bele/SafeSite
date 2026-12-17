from ultralytics import YOLO
from pathlib import Path
import cv2
import csv
from datetime import datetime

from compliance_engine import evaluate_all_workers

# ==========================================
# SAFESITE - REAL IMAGE SAFETY DETECTION
# ==========================================

# Load the trained model
MODEL_PATH = "models/best.pt"


# Automatically select the first available validation image
IMAGE_DIR = Path("dataset/construction-ppe/images/val")

IMAGE_FILES = sorted([
    file for file in IMAGE_DIR.iterdir()
    if file.suffix.lower() in [".jpg", ".jpeg", ".png"]
])

if not IMAGE_FILES:
    raise FileNotFoundError(
        "No validation images found!"
    )

IMAGE_PATH = IMAGE_FILES[0]

print("Selected test image:", IMAGE_PATH)

# Output locations
OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(exist_ok=True)

OUTPUT_IMAGE = OUTPUT_DIR / "safety_detection.jpg"
OUTPUT_CSV = OUTPUT_DIR / "safety_alerts.csv"

# Confidence threshold
CONFIDENCE_THRESHOLD = 0.35

# Load YOLO model
print("Loading SafeSite model...")
model = YOLO(MODEL_PATH)

print("Model loaded successfully!")


def detect_objects(image_path):
    """
    Run YOLO detection and convert predictions
    into the format expected by our compliance engine.
    """

    image = cv2.imread(str(image_path))

    if image is None:
        raise FileNotFoundError(
            f"Could not open image: {image_path}"
        )

    # Run object detection
    results = model.predict(
        source=str(image_path),
        conf=CONFIDENCE_THRESHOLD,
        device="cpu",
        verbose=False
    )

    result = results[0]

    detections = []

    # Convert YOLO detections into dictionaries
    if result.boxes is not None:

        for box in result.boxes:

            class_id = int(box.cls[0])
            confidence = float(box.conf[0])

            x1, y1, x2, y2 = map(
                int, box.xyxy[0].tolist()
            )

            class_name = result.names[class_id]

            detections.append({
                "class_name": class_name,
                "confidence": confidence,
                "box": [x1, y1, x2, y2]
            })

    return image, detections


def draw_worker_status(image, worker_results):
    """
    Draw a colored bounding box around each worker.
    """

    for worker in worker_results:

        x1, y1, x2, y2 = worker["worker_box"]

        status = worker["status"]
        color = worker["color"]
        worker_id = worker["worker_id"]

        label = f"Worker {worker_id}: {status}"

        # Draw worker bounding box
        cv2.rectangle(
            image,
            (x1, y1),
            (x2, y2),
            color,
            3
        )

        # Draw status label background
        cv2.rectangle(
            image,
            (x1, max(0, y1 - 30)),
            (x1 + 230, y1),
            color,
            -1
        )

        # Draw status text
        cv2.putText(
            image,
            label,
            (x1 + 5, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 255),
            2
        )

        # Print violations
        for violation in worker.get("violations", []):

            print(
                f"[{status}] Worker {worker_id}: "
                f"{violation}"
            )

        if status == "UNKNOWN":

            print(
                f"[UNKNOWN] Worker {worker_id}: "
                f"Could not confirm all PPE."
            )

    return image


def save_report(worker_results):
    """
    Save worker compliance results to CSV.
    """

    file_exists = OUTPUT_CSV.exists()

    with open(
        OUTPUT_CSV,
        "a",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.writer(file)

        if not file_exists:

            writer.writerow([
                "Timestamp",
                "Worker ID",
                "Status",
                "Violations"
            ])

        timestamp = datetime.now().isoformat(
            timespec="seconds"
        )

        for worker in worker_results:

            writer.writerow([
                timestamp,
                worker["worker_id"],
                worker["status"],
                "; ".join(worker.get("violations", []))
            ])


def main():

    image_path = Path(IMAGE_PATH)

    if not image_path.exists():

        raise FileNotFoundError(
            f"Image not found: {image_path}\n"
            "Edit IMAGE_PATH in detect_safety.py."
        )

    print("\nProcessing image:", image_path)

    image, detections = detect_objects(image_path)

    print("\nTotal objects detected:", len(detections))

    # Display individual object detections
    for detection in detections:

        print(
            detection["class_name"],
            "| Confidence:",
            round(detection["confidence"], 2)
        )

    # Evaluate each worker
    worker_results = evaluate_all_workers(detections)

    print("\n========== SAFETY REPORT ==========")

    if not worker_results:
        print("No workers detected.")

    for worker in worker_results:

        print(
            f"Worker {worker['worker_id']}: "
            f"{worker['status']}"
        )

        for violation in worker.get("violations", []):
            print("Violation:", violation)

        for item in worker.get("unverified_equipment", []):
            print("Unverified:", item)

    # Draw colored worker bounding boxes
    annotated_image = draw_worker_status(
        image,
        worker_results
    )

    # Save annotated image
    cv2.imwrite(
        str(OUTPUT_IMAGE),
        annotated_image
    )

    # Save compliance report
    save_report(worker_results)

    print("\n========== COMPLETED ==========")
    print("Annotated image:", OUTPUT_IMAGE)
    print("Safety report:", OUTPUT_CSV)

    # Display output
    cv2.imshow("SafeSite - Safety Monitoring", annotated_image)

    print("\nPress any key to close the image window.")

    cv2.waitKey(0)
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
