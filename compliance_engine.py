"""
SafeSite - PPE Compliance Engine

Responsibilities:
1. Associate PPE detections with individual workers.
2. Identify missing PPE.
3. Assign GREEN, PURPLE, RED or UNKNOWN status.
4. Return information needed for bounding boxes and alerts.

Bounding box format: [x1, y1, x2, y2]
Coordinates are in pixels.
"""

# Critical equipment: missing any of these means RED.
CRITICAL_PPE = {
    "no_helmet": "Missing Safety Helmet",
    "no_vest": "Missing Safety Vest",
    "no_boots": "Missing Safety Boots",
}

# Other equipment: missing these means PURPLE.
PARTIAL_PPE = {
    "no_gloves": "Missing Safety Gloves",
    "no_goggle": "Missing Safety Goggles",
}

# All five PPE categories required for GREEN status.
REQUIRED_PPE = {
    "helmet",
    "vest",
    "boots",
    "gloves",
    "goggles",
}

# Minimum confidence for accepting a detection.
MIN_CONFIDENCE = 0.35

# Colors use OpenCV's BGR format.
STATUS_COLORS = {
    "GREEN": (0, 200, 0),
    "PURPLE": (180, 0, 180),
    "RED": (0, 0, 255),
    "UNKNOWN": (0, 165, 255),
}


def is_associated(person_box, object_box):
    """
    Check whether an equipment detection belongs to a worker.

    We check how much of the equipment box lies inside
    the person's bounding box.
    """

    px1, py1, px2, py2 = person_box
    ox1, oy1, ox2, oy2 = object_box

    # Calculate intersection coordinates.
    ix1 = max(px1, ox1)
    iy1 = max(py1, oy1)
    ix2 = min(px2, ox2)
    iy2 = min(py2, oy2)

    # Calculate intersection area.
    intersection_width = max(0, ix2 - ix1)
    intersection_height = max(0, iy2 - iy1)
    intersection_area = intersection_width * intersection_height

    # Calculate equipment box area.
    object_area = max(0, ox2 - ox1) * max(0, oy2 - oy1)

    if object_area == 0:
        return False

    # At least 50% of the equipment box should be
    # inside the person's bounding box.
    overlap_ratio = intersection_area / object_area

    return overlap_ratio >= 0.50


def evaluate_worker(person_box, detections):
    """
    Evaluate the PPE compliance of one worker.

    Each detection must contain:
    {
        "class_name": "helmet",
        "confidence": 0.90,
        "box": [x1, y1, x2, y2]
    }
    """

    detected_ppe = set()
    missing_ppe = []

    for detection in detections:

        class_name = detection["class_name"]
        confidence = detection["confidence"]
        object_box = detection["box"]

        # Ignore weak detections.
        if confidence < MIN_CONFIDENCE:
            continue

        # Ignore detections belonging to other workers.
        if not is_associated(person_box, object_box):
            continue

        # Record positively detected PPE.
        if class_name in REQUIRED_PPE:
            detected_ppe.add(class_name)

        # Record explicitly detected missing critical PPE.
        if class_name in CRITICAL_PPE:
            missing_ppe.append(class_name)

        # Record explicitly detected missing partial PPE.
        if class_name in PARTIAL_PPE:
            missing_ppe.append(class_name)

    # -----------------------------------------
    # RULE 1: CRITICAL VIOLATION = RED
    # -----------------------------------------

    critical_violations = [
        item for item in missing_ppe
        if item in CRITICAL_PPE
    ]

    if critical_violations:

        # Include both critical and partial violations.
        all_violations = (
            [CRITICAL_PPE[item] for item in critical_violations]
            +
            [PARTIAL_PPE[item] for item in partial_violations]
        )

        return {
            "status": "RED",
            "color": STATUS_COLORS["RED"],
            "message": "CRITICAL SAFETY VIOLATION",
            "violations": all_violations,
            "worker_box": person_box,
        }
        
    # -----------------------------------------
    # RULE 2: PARTIAL VIOLATION = PURPLE
    # -----------------------------------------

    partial_violations = [
        item for item in missing_ppe
        if item in PARTIAL_PPE
    ]

    if partial_violations:

        return {
            "status": "PURPLE",
            "color": STATUS_COLORS["PURPLE"],
            "message": "PARTIAL PPE COMPLIANCE",
            "violations": [
                PARTIAL_PPE[item]
                for item in partial_violations
            ],
            "worker_box": person_box,
        }

    # -----------------------------------------
    # RULE 3: ALL PPE PRESENT = GREEN
    # -----------------------------------------

    if REQUIRED_PPE.issubset(detected_ppe):

        return {
            "status": "GREEN",
            "color": STATUS_COLORS["GREEN"],
            "message": "FULLY PPE COMPLIANT",
            "violations": [],
            "worker_box": person_box,
        }

    # -----------------------------------------
    # RULE 4: INSUFFICIENT EVIDENCE = UNKNOWN
    # -----------------------------------------

    unverified_equipment = sorted(
        REQUIRED_PPE - detected_ppe
    )

    return {
        "status": "UNKNOWN",
        "color": STATUS_COLORS["UNKNOWN"],
        "message": "PPE STATUS NOT CONFIRMED",
        "violations": [],
        "unverified_equipment": unverified_equipment,
        "worker_box": person_box,
    }


def evaluate_all_workers(detections):
    """
    Evaluate every detected person independently.
    """

    workers = [
        detection for detection in detections
        if detection["class_name"] == "Person"
        and detection["confidence"] >= MIN_CONFIDENCE
    ]

    results = []

    for worker_id, worker in enumerate(workers, start=1):

        result = evaluate_worker(
            worker["box"],
            detections
        )

        result["worker_id"] = worker_id

        results.append(result)

    return results
