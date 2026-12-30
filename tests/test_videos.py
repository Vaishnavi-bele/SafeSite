"""Run SafeSite PPE detection on construction videos (real-world testing).

Processes 2 frames per second (efficient!) and requires 2 consecutive
violation frames before triggering a cooldown-limited alert event.
Saves annotated preview videos + a keyframe snapshot for each video.
"""

import sys
from pathlib import Path
import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.detector import SafetyDetector

VIDEO_DIR = Path("samples/videos")
OUT_DIR = Path("outputs/videos")
SAMPLE_FPS = 2.0
CONFIRM_FRAMES = 2
ALERT_COOLDOWN_SEC = 30.0


def test_video(video_path: Path, detector: SafetyDetector) -> None:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        print(f"[SKIP] Could not open {video_path}")
        return

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    step = max(1, int(round(fps / SAMPLE_FPS)))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_video = OUT_DIR / f"{video_path.stem}_annotated.mp4"
    writer = cv2.VideoWriter(str(out_video), cv2.VideoWriter_fourcc(*"mp4v"), SAMPLE_FPS, (width, height))

    frame_idx = 0
    sampled = 0
    viol_frames = 0
    consec_viol = 0
    alerts_triggered = 0
    last_alert_sec = -999.0
    totals = {"Person": 0, "helmet": 0, "vest": 0, "no_helmet": 0, "no_vest": 0}
    best_snapshot = None
    best_score = -1

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if frame_idx % step == 0:
            res = detector.detect(frame, conf=0.30, violation_conf=0.20)
            sampled += 1
            for k in totals:
                totals[k] += res["counts"][k]

            annotated = cv2.imdecode(np.frombuffer(res["annotated_bytes"], np.uint8), cv2.IMREAD_COLOR)
            writer.write(annotated)

            sec = frame_idx / fps
            if res["status"] == "VIOLATION":
                viol_frames += 1
                consec_viol += 1
                if consec_viol >= CONFIRM_FRAMES and (sec - last_alert_sec) >= ALERT_COOLDOWN_SEC:
                    alerts_triggered += 1
                    last_alert_sec = sec
            else:
                consec_viol = 0

            # Keep the most informative frame as a quick visual snapshot
            score = res["counts"]["no_helmet"] * 5 + res["counts"]["no_vest"] * 4 + res["counts"]["Person"]
            if score > best_score:
                best_score = score
                best_snapshot = res["annotated_bytes"]

        frame_idx += 1

    cap.release()
    writer.release()

    if best_snapshot:
        (OUT_DIR / f"{video_path.stem}_keyframe.jpg").write_bytes(best_snapshot)

    print(f"[VIDEO] {video_path.name}")
    print(f"        Sampled frames : {sampled} (~{SAMPLE_FPS} fps)")
    print(f"        Violation frames: {viol_frames}/{sampled} | Alerts (cooldown {ALERT_COOLDOWN_SEC:.0f}s): {alerts_triggered}")
    print(f"        Detections sum : {totals}")
    print(f"        Saved          : {out_video} + keyframe")


def main():
    detector = SafetyDetector()
    videos = sorted(VIDEO_DIR.glob("*.mp4"))
    if not videos:
        print(f"No videos found in {VIDEO_DIR}")
        return
    print(f"=== SafeSite Video Testing ({len(videos)} videos) ===")
    for v in videos:
        test_video(v, detector)


if __name__ == "__main__":
    main()
