from ultralytics import YOLO
import torch

# Load our trained SafeSite model
model = YOLO("models/best.pt")

print("SafeSite trained model loaded successfully!")

print("\nModel classes:")

for class_id, class_name in model.names.items():
    print(class_id, ":", class_name)

# Check the model is configured for 12 classes
print("\nTotal classes:", len(model.names))

assert len(model.names) == 12, "Expected 12 classes!"

# Run a sample prediction on a validation image
image_path = (
    "dataset/construction-ppe/images/val/"
    + "some_image.jpg"
)

print("\nModel loading test completed.")
