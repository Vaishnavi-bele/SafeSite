from compliance_engine import evaluate_all_workers

# Simulated worker bounding box
person_box = [100, 50, 300, 450]

# Equipment bounding boxes
equipment_boxes = {
    "helmet": [150, 60, 190, 110],
    "vest": [130, 130, 230, 240],
    "boots": [130, 380, 230, 440],
    "gloves": [110, 150, 135, 180],
    "goggles": [155, 80, 185, 95],
}

# Explicit missing-PPE annotation boxes
missing_boxes = {
    "no_helmet": [150, 60, 190, 110],
    "no_vest": [130, 130, 230, 240],
    "no_boots": [130, 380, 230, 440],
    "no_gloves": [110, 150, 135, 180],
    "no_goggle": [155, 80, 185, 95],
}


def make_detection(class_name, box):
    return {
        "class_name": class_name,
        "confidence": 0.95,
        "box": box
    }


def create_worker_detections(
    missing_equipment=None,
    violation_classes=None
):
    """
    missing_equipment:
        PPE objects that should not be detected.

    violation_classes:
        Explicit no-PPE classes detected by the model.
    """

    missing_equipment = missing_equipment or []
    violation_classes = violation_classes or []

    detections = [
        make_detection("Person", person_box)
    ]

    # Add PPE that is present.
    for equipment, box in equipment_boxes.items():

        if equipment not in missing_equipment:
            detections.append(
                make_detection(equipment, box)
            )

    # Add explicit missing-PPE detections.
    for violation in violation_classes:

        detections.append(
            make_detection(
                violation,
                missing_boxes[violation]
            )
        )

    return detections


# Test 1: All five PPE items detected.
green_test = create_worker_detections()


# Test 2: Gloves missing and explicitly detected as no_gloves.
purple_test = create_worker_detections(
    missing_equipment=["gloves"],
    violation_classes=["no_gloves"]
)


# Test 3: Helmet missing and explicitly detected as no_helmet.
red_test = create_worker_detections(
    missing_equipment=["helmet"],
    violation_classes=["no_helmet"]
)


# Test 4: Goggles not detected, but no_goggle is also not detected.
# The correct status should be UNKNOWN.
unknown_test = create_worker_detections(
    missing_equipment=["goggles"]
)


# Run all tests.
tests = [
    ("FULL PPE", green_test, "GREEN"),
    ("MISSING GLOVES", purple_test, "PURPLE"),
    ("MISSING HELMET", red_test, "RED"),
    ("UNCONFIRMED PPE", unknown_test, "UNKNOWN"),
]

print("\n========== SAFESITE COMPLIANCE TESTS ==========\n")

for name, detections, expected in tests:

    results = evaluate_all_workers(detections)

    actual = results[0]["status"] if results else "NO WORKER"

    print(name)
    print("Expected:", expected)
    print("Actual:", actual)
    print("Result:", "PASS" if actual == expected else "FAIL")
    print("-" * 45)
