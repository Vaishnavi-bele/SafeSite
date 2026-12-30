"""Train a 5-class CNN-based YOLO11s model to maximize PPE & violation recall.

Key upgrades over the baseline:
- 5 target classes only (drops gloves/boots/goggles/forklift)
- yolo11s.pt (9.4M params vs 2.6M in yolo11n) for better small-head features
- imgsz=800 + light erasing=0.15 so tiny `no_helmet` heads are not lost
- Oversampled train list (2x images containing no_helmet or no_vest)
- cos_lr=True, cls=0.8, patience=15, cache=True
"""

from pathlib import Path
import shutil
import torch
from ultralytics import YOLO


def pick_device() -> str:
    if torch.cuda.is_available():
        return "0"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def print_metrics(title: str, metrics, names: dict):
    print(f"\n=== {title} ===")
    print(
        f"Overall    -> P: {metrics.box.mp:.3f} | R: {metrics.box.mr:.3f} | "
        f"mAP@50: {metrics.box.map50:.3f} | mAP@50-95: {metrics.box.map:.3f}"
    )
    for cid, label in names.items():
        p, r, ap50, ap = metrics.box.class_result(cid)
        print(f"  {label:10s} -> P: {p:.3f} | R: {r:.3f} | mAP@50: {ap50:.3f} | mAP@50-95: {ap:.3f}")


def main():
    device = pick_device()
    print(f"Training 5-class YOLO11s on device: {device}")

    model = YOLO("yolo11s.pt")

    results = model.train(
        data="scripts/data.yaml",
        epochs=50,
        patience=15,
        imgsz=800,
        batch=8,
        device=device,
        cos_lr=True,
        cls=0.8,
        scale=0.5,
        erasing=0.15,       # Lower random erasing so tiny heads stay visible
        mosaic=1.0,
        close_mosaic=10,
        cache=True,
        project="safesite_runs",
        name="yolo11s_5cls_800",
        exist_ok=True,
        seed=42,
        plots=True,
    )

    best_weights = Path(results.save_dir) / "weights" / "best.pt"
    target = Path("models/best.pt")
    target.parent.mkdir(parents=True, exist_ok=True)
    if best_weights.exists():
        shutil.copy(best_weights, target)
        print(f"Saved trained model to: {target}")

    # Evaluate on the untouched 200-image val split
    best_model = YOLO(str(target))
    m_std = best_model.val(data="scripts/data.yaml", imgsz=800, device=device, verbose=False)
    print_metrics("Validation (standard YOLO F1-optimal threshold)", m_std, best_model.names)

    m_low = best_model.val(data="scripts/data.yaml", imgsz=800, conf=0.20, device=device, verbose=False)
    print_metrics("Validation (high-recall alert threshold conf=0.20)", m_low, best_model.names)


if __name__ == "__main__":
    main()
