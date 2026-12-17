from pathlib import Path
import cv2
import yaml
import matplotlib.pyplot as plt

# Load dataset configuration
with open("data.yaml", "r", encoding="utf-8") as file:
    config = yaml.safe_load(file)

dataset_path = Path(config["path"])
class_names = config["names"]

# Select training images
image_folder = dataset_path / "images" / "train"
label_folder = dataset_path / "labels" / "train"

# Select the first 4 images for visualization
image_paths = sorted(image_folder.glob("*.jpg"))[:4]

if not image_paths:
    raise FileNotFoundError("No JPG images found in training folder.")

# Create a 2x2 visualization
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
axes = axes.flatten()

for index, image_path in enumerate(image_paths):

    # Read image using OpenCV
    image = cv2.imread(str(image_path))

    if image is None:
        print("Could not read:", image_path)
        continue

    # Convert BGR to RGB for Matplotlib
    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

    image_height, image_width = image.shape[:2]

    # Find matching annotation file
    label_path = label_folder / f"{image_path.stem}.txt"

    if not label_path.exists():
        print("Missing annotation:", label_path)
        continue

    # Read YOLO annotations
    with open(label_path, "r", encoding="utf-8") as file:
        annotations = file.readlines()

    # Draw every annotated bounding box
    for annotation in annotations:

        values = annotation.strip().split()

        class_id = int(values[0])
        x_center, y_center, width, height = map(float, values[1:])

        # Convert normalized YOLO coordinates to pixel coordinates
        x_center *= image_width
        y_center *= image_height
        width *= image_width
        height *= image_height

        x1 = int(x_center - width / 2)
        y1 = int(y_center - height / 2)
        x2 = int(x_center + width / 2)
        y2 = int(y_center + height / 2)

        # Keep coordinates inside the image
        x1 = max(0, min(x1, image_width - 1))
        y1 = max(0, min(y1, image_height - 1))
        x2 = max(0, min(x2, image_width - 1))
        y2 = max(0, min(y2, image_height - 1))

        # Get class name
        class_name = class_names[class_id]

        # Draw bounding box
        cv2.rectangle(
            image,
            (x1, y1),
            (x2, y2),
            (0, 255, 0),
            2
        )

        # Draw class label
        cv2.putText(
            image,
            class_name,
            (x1, max(y1 - 8, 15)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 0, 0),
            2
        )

    # Display annotated image
    axes[index].imshow(image)
    axes[index].set_title(image_path.name)
    axes[index].axis("off")

# Hide unused plot areas
for index in range(len(image_paths), len(axes)):
    axes[index].axis("off")

plt.tight_layout()
plt.show()
