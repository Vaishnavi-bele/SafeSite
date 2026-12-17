from ultralytics import YOLO
import torch

# ==========================================
# SAFESITE - FIRST YOLO TRAINING EXPERIMENT
# ==========================================

# Always use CPU for this experiment
device = "cpu"

print("Starting SafeSite training...")
print("PyTorch version:", torch.__version__)
print("Training device:", device)

# Load a pretrained lightweight YOLO11 nano model.
# The pretrained weights will be downloaded if not present.
model = YOLO("yolo11n.pt")

# Train the model on our construction PPE dataset
results = model.train(

    # Dataset configuration
    data="data.yaml",

    # Initial experiment settings
    epochs=5,
    imgsz=416,
    batch=4,

    # CPU configuration
    device=device,
    workers=0,

    # Reproducibility
    seed=42,

    # Training output
    project="runs/detect",
    name="safesite_baseline",
    exist_ok=True,

    # Save useful training results
    save=True,
    plots=True,

    # Disable caching to reduce RAM usage
    cache=False
)

print("\nTraining experiment completed!")

print("Best model location:")
print("runs/detect/safesite_baseline/weights/best.pt")

print("Last model location:")
print("runs/detect/safesite_baseline/weights/last.pt")
