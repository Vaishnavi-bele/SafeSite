from pathlib import Path
from collections import Counter
import yaml

# Load dataset configuration
with open("data.yaml", "r", encoding="utf-8") as file:
    config = yaml.safe_load(file)

dataset_path = Path(config["path"])
class_names = config["names"]

# Store separate counts for training and validation
split_counts = {
    "train": Counter(),
    "val": Counter()
}

for split in ["train", "val"]:

    label_folder = dataset_path / "labels" / split

    for label_file in label_folder.glob("*.txt"):

        with open(label_file, "r", encoding="utf-8") as file:

            for line in file:

                values = line.strip().split()

                if values:
                    class_id = int(values[0])
                    split_counts[split][class_id] += 1

# Print exact class distribution
print("\n========== CLASS DISTRIBUTION ==========")

print(f"{'Class':<15} {'Training':>10} {'Validation':>12} {'Total':>10}")

for class_id, class_name in class_names.items():

    train_count = split_counts["train"][class_id]
    val_count = split_counts["val"][class_id]

    print(
        f"{class_name:<15} "
        f"{train_count:>10} "
        f"{val_count:>12} "
        f"{train_count + val_count:>10}"
    )

print("\nTotal training annotations:",
      sum(split_counts["train"].values()))

print("Total validation annotations:",
      sum(split_counts["val"].values()))

print("Total annotations:",
      sum(split_counts["train"].values()) +
      sum(split_counts["val"].values()))
