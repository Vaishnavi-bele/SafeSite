"""Core YOLO inference, per-worker PPE matching, and CSV alert logging."""

import csv
from datetime import datetime
import os
from pathlib import Path
import cv2
import numpy as np
from ultralytics import YOLO

# 5-class SafeSite model IDs (matches data.yaml)
TARGET_CLASSES = {
    0: "helmet",
    1: "vest",
    2: "Person",
    3: "no_helmet",
    4: "no_vest",
}
VIOLATION_CLASSES = {
    "no_helmet": "Missing Helmet",
    "no_vest": "Missing Safety Vest",
}
ALERT_LOG_PATH = Path("outputs/safety_alerts.csv")

# BGR colors for bounding boxes
COLORS = {
    "helmet": (40, 180, 70),      # Green
    "vest": (40, 180, 70),        # Green
    "Person": (220, 130, 30),     # Blue
    "no_helmet": (40, 40, 230),   # Red
    "no_vest": (40, 40, 230),     # Red
    "SAFE": (40, 180, 70),        # Green
    "VIOLATION": (40, 40, 230),   # Red
    "UNKNOWN": (0, 165, 255),     # Orange
}


def is_inside_person(person_box: list[int], obj_box: list[int], min_overlap: float = 0.50) -> bool:
    """Return True if at least `min_overlap` of obj_box lies inside person_box."""
    px1, py1, px2, py2 = person_box
    ox1, oy1, ox2, oy2 = obj_box
    inter_w = max(0, min(px2, ox2) - max(px1, ox1))
    inter_h = max(0, min(py2, oy2) - max(py1, oy1))
    obj_area = max(0, ox2 - ox1) * max(0, oy2 - oy1)
    return obj_area > 0 and (inter_w * inter_h) / obj_area >= min_overlap


def _draw_label(img: np.ndarray, text: str, x: int, y: int, color: tuple[int, int, int]):
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
    cv2.rectangle(img, (x, max(0, y - th - 8)), (x + tw + 6, y), color, -1)
    cv2.putText(img, text, (x + 3, max(th, y - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)


def log_alerts_csv(image_name: str, workers: list[dict], stray_violations: list[str]) -> None:
    """Append detection status rows to outputs/safety_alerts.csv."""
    ALERT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_header = not ALERT_LOG_PATH.exists()
    timestamp = datetime.now().isoformat(timespec="seconds")

    with ALERT_LOG_PATH.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(["Timestamp", "Image", "Worker ID", "Status", "Violations"])
        for w in workers:
            writer.writerow([timestamp, image_name, w["worker_id"], w["status"], "; ".join(w["violations"])])
        if stray_violations:
            writer.writerow([timestamp, image_name, "unassigned", "VIOLATION", "; ".join(stray_violations)])


def read_recent_alerts(limit: int = 20) -> list[dict]:
    """Return the most recent CSV alert log entries."""
    if not ALERT_LOG_PATH.exists():
        return []
    with ALERT_LOG_PATH.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows[-limit:][::-1]


class SafetyDetector:
    """Wraps a trained 5-class YOLO model with per-worker PPE compliance checks."""

    def __init__(self, model_path: str | None = None):
        self.model_path = model_path or os.getenv("MODEL_PATH", "models/best.pt")
        self.model = YOLO(self.model_path) if Path(self.model_path).exists() else None
        # Use model's own class names when available (works with both 5-class and 12-class weights)
        self.class_map = {
            cid: name for cid, name in (self.model.names.items() if self.model else TARGET_CLASSES.items())
            if name in TARGET_CLASSES.values()
        }

    @property
    def is_loaded(self) -> bool:
        return self.model is not None

    def detect(
        self,
        image_bgr: np.ndarray,
        conf: float = 0.30,
        violation_conf: float = 0.20,
        imgsz: int = 800,
    ) -> dict:
        """Run PPE detection with lower violation_conf for higher no_helmet/no_vest recall."""
        if not self.is_loaded:
            raise FileNotFoundError(f"Model not found at '{self.model_path}'. Run 'python train.py' first.")

        run_thresh = min(conf, violation_conf)
        results = self.model.predict(source=image_bgr, conf=run_thresh, imgsz=imgsz, verbose=False)[0]
        annotated = image_bgr.copy()

        counts = {"Person": 0, "helmet": 0, "vest": 0, "no_helmet": 0, "no_vest": 0}
        detections, persons, items = [], [], []

        for box in results.boxes:
            cls_id = int(box.cls[0])
            if cls_id not in self.class_map:
                continue

            label = self.class_map[cls_id]
            score = round(float(box.conf[0]), 3)
            needed = violation_conf if label in VIOLATION_CLASSES else conf
            if score < needed:
                continue

            bbox = [int(v) for v in box.xyxy[0]]
            det = {"label": label, "confidence": score, "bbox": bbox}
            counts[label] += 1
            detections.append(det)
            (persons if label == "Person" else items).append(det)

        matched_indices = set()
        workers = []
        for idx, person in enumerate(persons, start=1):
            pbox = person["bbox"]
            has_ppe = set()
            w_violations = []

            for i, item in enumerate(items):
                if is_inside_person(pbox, item["bbox"]):
                    matched_indices.add(i)
                    if item["label"] in ("helmet", "vest"):
                        has_ppe.add(item["label"])
                    elif item["label"] in VIOLATION_CLASSES:
                        w_violations.append(VIOLATION_CLASSES[item["label"]])

            if w_violations:
                w_status = "VIOLATION"
            elif {"helmet", "vest"}.issubset(has_ppe):
                w_status = "SAFE"
            else:
                w_status = "UNKNOWN"

            workers.append({
                "worker_id": idx,
                "status": w_status,
                "ppe_found": sorted(has_ppe),
                "violations": sorted(set(w_violations)),
                "bbox": pbox,
            })

        stray_violations = sorted({
            VIOLATION_CLASSES[item["label"]]
            for i, item in enumerate(items)
            if i not in matched_indices and item["label"] in VIOLATION_CLASSES
        })

        for item in items:
            x1, y1, x2, y2 = item["bbox"]
            color = COLORS[item["label"]]
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            _draw_label(annotated, f"{item['label']} {item['confidence']:.2f}", x1, y1, color)

        for w in workers:
            x1, y1, x2, y2 = w["bbox"]
            color = COLORS[w["status"]]
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 3)
            _draw_label(annotated, f"Worker {w['worker_id']}: {w['status']}", x1, y1, color)

        violations = []
        if counts["no_helmet"] > 0:
            violations.append(f"Missing Helmet ({counts['no_helmet']})")
        if counts["no_vest"] > 0:
            violations.append(f"Missing Safety Vest ({counts['no_vest']})")

        if any(w["status"] == "VIOLATION" for w in workers) or stray_violations:
            overall_status = "VIOLATION"
        elif any(w["status"] == "SAFE" for w in workers):
            overall_status = "SAFE"
        else:
            overall_status = "UNKNOWN" if workers else "SAFE"

        ok, jpeg = cv2.imencode(".jpg", annotated)
        return {
            "status": overall_status,
            "counts": counts,
            "workers": workers,
            "violations": violations,
            "stray_violations": stray_violations,
            "detections": detections,
            "annotated_bytes": jpeg.tobytes() if ok else b"",
        }
