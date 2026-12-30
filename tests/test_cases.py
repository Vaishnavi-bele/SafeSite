"""Two simple end-to-end test cases for SafeSite (with per-worker & CSV checks)."""

import sys
from pathlib import Path
import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.detector import ALERT_LOG_PATH, SafetyDetector, log_alerts_csv

OUT_DIR = Path("outputs")
OUT_DIR.mkdir(exist_ok=True)


def run_case(name: str, image_path: str, expected_status: str, detector: SafetyDetector) -> bool:
    img = cv2.imread(image_path)
    assert img is not None, f"Could not load image: {image_path}"

    result = detector.detect(img, conf=0.30, violation_conf=0.20)
    out_file = OUT_DIR / f"{name}.jpg"
    out_file.write_bytes(result["annotated_bytes"])
    log_alerts_csv(Path(image_path).name, result["workers"], result["stray_violations"])

    passed = result["status"] == expected_status
    tag = "PASS" if passed else "FAIL"
    print(f"[{tag}] {name}")
    print(f"       Expected: {expected_status} | Got: {result['status']}")
    print(f"       Counts  : {result['counts']}")
    for w in result["workers"]:
        print(f"       Worker {w['worker_id']}: {w['status']} | PPE={w['ppe_found']} | Violations={w['violations']}")
    print(f"       Output  : {out_file}")
    return passed


def main():
    detector = SafetyDetector()
    print("=== SafeSite: 2 Test Cases ===")

    c1 = run_case(
        "case1_compliant",
        "samples/case1_compliant.jpg",
        expected_status="SAFE",
        detector=detector,
    )
    c2 = run_case(
        "case2_violation",
        "samples/case2_violation.jpg",
        expected_status="VIOLATION",
        detector=detector,
    )

    print(f"\nCSV log updated: {ALERT_LOG_PATH} ({ALERT_LOG_PATH.exists()})")
    print(f"Summary: {int(c1) + int(c2)}/2 test cases passed.")
    if not (c1 and c2):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
