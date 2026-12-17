from pathlib import Path
import yaml

# Load our SafeSite dataset configuration
with open("data.yaml", "r", encoding="utf-8") as file:
    config = yaml.safe_load(file)

dataset_path = Path(config["path"])
class_names = config["names"]

# Supported image formats
image_extensions = {".jpg", ".jpeg", ".png"}

total_images = 0
total_labels = 0
missing_labels = []
missing_images = []
empty_labels = []
invalid_annotations = []
invalid_class_ids = []

# Check both training and validation datasets
for split in ["train", "val"]:

    image_folder = dataset_path / "images" / split
    label_folder = dataset_path / "labels" / split

    images = {
        image.stem: image
        for image in image_folder.iterdir()
        if image.is_file() and image.suffix.lower() in image_extensions
    }

    labels = {
        label.stem: label
        for label in label_folder.glob("*.txt")
    }

    print(f"\nChecking {split.upper()} dataset...")

    total_images += len(images)
    total_labels += len(labels)

    # Find images without corresponding annotation files
    for image_name in images:
        if image_name not in labels:
            missing_labels.append(f"{split}/{image_name}")

    # Find annotation files without corresponding images
    for label_name in labels:
        if label_name not in images:
            missing_images.append(f"{split}/{label_name}")

    # Validate annotation contents
    for label_name, label_path in labels.items():

        content = label_path.read_text(encoding="utf-8").strip()

        # Empty labels can represent images with no annotated objects.
        if not content:
            empty_labels.append(f"{split}/{label_name}")
            continue

        for line_number, line in enumerate(content.splitlines(), start=1):

            values = line.split()

            # YOLO detection format:
            # class_id x_center y_center width height
            if len(values) != 5:
                invalid_annotations.append(
                    f"{label_path}, line {line_number}: expected 5 values"
                )
                continue

            try:
                class_id = int(values[0])
                x_center, y_center, width, height = map(float, values[1:])
            except ValueError:
                invalid_annotations.append(
                    f"{label_path}, line {line_number}: non-numeric value"
                )
                continue

            # Check whether class ID exists in data.yaml
            if class_id not in class_names:
                invalid_class_ids.append(
                    f"{label_path}, line {line_number}: class {class_id}"
                )

            # YOLO coordinates should be normalized between 0 and 1.
            coordinates = [x_center, y_center, width, height]

            if not all(0 <= value <= 1 for value in coordinates):
                invalid_annotations.append(
                    f"{label_path}, line {line_number}: coordinate outside 0-1"
                )

            if width <= 0 or height <= 0:
                invalid_annotations.append(
                    f"{label_path}, line {line_number}: invalid box dimensions"
                )

    print("Images:", len(images))
    print("Label files:", len(labels))

# Final report
print("\n========== DATASET VALIDATION REPORT ==========")

print("Total images:", total_images)
print("Total label files:", total_labels)
print("Images missing labels:", len(missing_labels))
print("Labels missing images:", len(missing_images))
print("Empty annotation files:", len(empty_labels))
print("Invalid annotations:", len(invalid_annotations))
print("Invalid class IDs:", len(invalid_class_ids))

# Show details if problems are found
for title, problems in [
    ("Missing labels", missing_labels),
    ("Missing images", missing_images),
    ("Invalid annotations", invalid_annotations),
    ("Invalid class IDs", invalid_class_ids)
]:
    if problems:
        print(f"\n{title}:")
        for problem in problems[:10]:
            print("-", problem)

print("\n========== VALIDATION FINISHED ==========")
