"""FastAPI backend for SafeSite image & video PPE detection, CSV logging, and Telegram alerts."""

import base64
import os
from pathlib import Path
import tempfile
import uuid

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from src.detector import SafetyDetector, is_inside_person, log_alerts_csv, read_recent_alerts
from src import telegram_bot

app = FastAPI(title="SafeSite API", version="2.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VIDEO_OUT_DIR = PROJECT_ROOT / "outputs" / "videos"
detector = SafetyDetector(model_path=str(PROJECT_ROOT / "models" / "best.pt"))


def decode_image(raw_bytes: bytes) -> np.ndarray:
    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=400, detail="Invalid image file.")
    return image


def _iou(box_a: list[int], box_b: list[int]) -> float:
    ix = max(0, min(box_a[2], box_b[2]) - max(box_a[0], box_b[0]))
    iy = max(0, min(box_a[3], box_b[3]) - max(box_a[1], box_b[1]))
    inter = ix * iy
    if inter <= 0:
        return 0.0
    area_a = max(1, (box_a[2] - box_a[0]) * (box_a[3] - box_a[1]))
    area_b = max(1, (box_b[2] - box_b[0]) * (box_b[3] - box_b[1]))
    return inter / (area_a + area_b - inter)


class _WorkerTracker:
    """Keeps consistent W-01/W-02 IDs and suppresses 1-frame violation flickers."""

    def __init__(self, confirm_frames: int = 2, max_missed: int = 6):
        self.confirm_frames = confirm_frames
        self.max_missed = max_missed
        self.next_id = 1
        self.tracks: dict[int, dict] = {}

    def update(self, raw_workers: list[dict], frame_num: int) -> list[dict]:
        assigned_tracks: set[int] = set()
        stabilized: list[dict] = []

        for w in raw_workers:
            box = w["bbox"]
            best_tid = None
            best_score = 0.0
            cx = (box[0] + box[2]) / 2.0
            cy = (box[1] + box[3]) / 2.0
            w_h = max(40.0, box[3] - box[1])

            for tid, tr in self.tracks.items():
                if tid in assigned_tracks:
                    continue
                iou = _iou(box, tr["bbox"])
                tcx = (tr["bbox"][0] + tr["bbox"][2]) / 2.0
                tcy = (tr["bbox"][1] + tr["bbox"][3]) / 2.0
                dist = ((cx - tcx) ** 2 + (cy - tcy) ** 2) ** 0.5
                if iou >= 0.20:
                    score = iou + 1.0
                elif dist <= w_h * 0.9:
                    score = max(0.0, 1.0 - dist / (w_h * 1.2))
                else:
                    continue
                if score > best_score:
                    best_score = score
                    best_tid = tid

            if best_tid is None:
                best_tid = self.next_id
                self.next_id += 1
                self.tracks[best_tid] = {
                    "bbox": box,
                    "last_frame": frame_num,
                    "history": [],
                    "last_good_status": w["status"],
                    "last_good_ppe": list(w["ppe_found"]),
                }

            tr = self.tracks[best_tid]
            assigned_tracks.add(best_tid)
            tr["bbox"] = box
            tr["last_frame"] = frame_num
            tr["history"].append({
                "status": w["status"],
                "ppe_found": list(w["ppe_found"]),
                "violations": list(w["violations"]),
            })
            if len(tr["history"]) > 4:
                tr["history"] = tr["history"][-4:]

            recent = tr["history"][-3:]
            # Confirm each missing item only if seen in >= confirm_frames of the last 3 frames
            confirmed_viols = [
                gear
                for gear in ("Helmet", "Vest")
                if sum(1 for h in recent if gear in h["violations"]) >= self.confirm_frames
            ]

            if confirmed_viols:
                status = "VIOLATION"
                ppe = w["ppe_found"]
                viols = confirmed_viols
            elif w["status"] == "VIOLATION":
                # Single-frame flicker: preserve the worker's last stable status instead of false alarm
                status = "SAFE" if any(h["status"] == "SAFE" for h in recent[:-1]) else "UNKNOWN"
                ppe = tr["last_good_ppe"] if status == "SAFE" else w["ppe_found"]
                viols = []
            else:
                status = w["status"]
                ppe = w["ppe_found"]
                viols = []

            if status == "SAFE":
                tr["last_good_status"] = "SAFE"
                tr["last_good_ppe"] = list(ppe)

            stabilized.append({
                "worker_id": best_tid,
                "status": status,
                "ppe_found": ppe,
                "violations": viols,
                "bbox": box,
            })

        # Drop stale tracks
        stale = [tid for tid, tr in self.tracks.items() if frame_num - tr["last_frame"] > self.max_missed]
        for tid in stale:
            del self.tracks[tid]

        stabilized.sort(key=lambda x: x["worker_id"])
        return stabilized


def _open_browser_video_writer(out_stem: Path, fps: float, width: int, height: int) -> tuple[cv2.VideoWriter, Path, str]:
    """Open the best browser-playable video codec (H.264 mp4 -> VP8 webm -> mp4v)."""
    VIDEO_OUT_DIR.mkdir(parents=True, exist_ok=True)
    for codec, ext, mime in [
        ("avc1", ".mp4", "video/mp4"),
        ("VP80", ".webm", "video/webm"),
        ("mp4v", ".mp4", "video/mp4"),
    ]:
        path = out_stem.with_suffix(ext)
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*codec), max(1.0, fps), (width, height))
        if writer.isOpened():
            return writer, path, mime
        writer.release()
    raise HTTPException(status_code=500, detail="Could not initialize video encoder.")


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model_loaded": detector.is_loaded,
        "model_path": detector.model_path,
        "telegram_configured": telegram_bot.is_configured(),
    }


@app.get("/alerts")
def get_alerts(limit: int = 20):
    return {"alerts": read_recent_alerts(limit=limit)}


@app.post("/detect")
async def detect_ppe(
    file: UploadFile = File(...),
    conf: float = Form(0.28),
    violation_conf: float = Form(0.30),
    person_conf: float = Form(0.22),
    imgsz: int = Form(1280),
    send_alert: bool = Form(False),
):
    """Detect PPE compliance on a single site photo and return annotated image + worker roster."""
    if not detector.is_loaded:
        raise HTTPException(status_code=503, detail=f"Model not found at '{detector.model_path}'.")

    image = decode_image(await file.read())
    result = detector.detect(
        image,
        conf=conf,
        violation_conf=violation_conf,
        person_conf=person_conf,
        imgsz=imgsz,
    )
    log_alerts_csv(file.filename or "upload.jpg", result["workers"], result["stray_violations"])

    alert_sent = False
    alert_message = ""
    if send_alert and result["status"] == "VIOLATION":
        alert_sent, alert_message = telegram_bot.send_safety_alert(
            result["annotated_bytes"],
            result["violations"],
            result["counts"],
        )

    return {
        "status": result["status"],
        "counts": result["counts"],
        "summary": result["summary"],
        "workers": result["workers"],
        "violations": result["violations"],
        "missing_gear": result["missing_gear"],
        "alert_sent": alert_sent,
        "alert_message": alert_message,
        "annotated_image_b64": base64.b64encode(result["annotated_bytes"]).decode("utf-8"),
    }


@app.post("/detect-video")
async def detect_video(
    file: UploadFile = File(...),
    conf: float = Form(0.28),
    violation_conf: float = Form(0.30),
    person_conf: float = Form(0.22),
    imgsz: int = Form(1280),
    sample_fps: float = Form(2.0),
    send_alert: bool = Form(False),
):
    """Process an uploaded video at high resolution and return annotated video + keyframe worker roster."""
    if not detector.is_loaded:
        raise HTTPException(status_code=503, detail=f"Model not found at '{detector.model_path}'.")

    suffix = Path(file.filename or "video.mp4").suffix or ".mp4"
    tmp_path = None
    writer = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(await file.read())
            tmp_path = tmp.name

        cap = cv2.VideoCapture(tmp_path)
        if not cap.isOpened():
            raise HTTPException(status_code=400, detail="Could not open video file.")

        src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        duration_sec = (total_frames / src_fps) if total_frames > 0 and src_fps > 0 else 0.0

        # Process cleanly at high resolution while capping total frames for reasonable CPU speed
        target_fps = min(src_fps, max(1.0, sample_fps))
        max_samples = 120
        if duration_sec > 0 and (duration_sec * target_fps) > max_samples:
            target_fps = max(1.0, max_samples / duration_sec)
        step = max(1, int(round(src_fps / target_fps)))
        out_fps = max(1.0, src_fps / step)

        # Ensure even dimensions for H.264 compatibility
        out_w = width if width % 2 == 0 else width - 1
        out_h = height if height % 2 == 0 else height - 1
        job_id = uuid.uuid4().hex[:10]
        writer, out_path, out_mime = _open_browser_video_writer(
            VIDEO_OUT_DIR / f"safesite_{job_id}",
            out_fps,
            out_w,
            out_h,
        )

        frame_idx = 0
        sampled_frames = 0
        violation_frames = 0
        no_helmet_frames = 0
        no_vest_frames = 0
        missing_set: set[str] = set()
        best_score = -1
        best_result = None
        best_raw_frame = None
        best_time_sec = 0.0
        tracker = _WorkerTracker(confirm_frames=2, max_missed=6)

        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if frame_idx % step == 0:
                res = detector.detect(
                    frame,
                    conf=conf,
                    violation_conf=violation_conf,
                    person_conf=person_conf,
                    imgsz=imgsz,
                )
                sampled_frames += 1

                # Stabilize worker IDs & suppress single-frame violation flickers
                stable_workers = tracker.update(res["workers"], sampled_frames)
                safe_w = sum(1 for w in stable_workers if w["status"] == "SAFE")
                viol_w = sum(1 for w in stable_workers if w["status"] == "VIOLATION")
                unk_w = sum(1 for w in stable_workers if w["status"] == "UNKNOWN")
                total_w = len(stable_workers)
                decided = safe_w + viol_w
                comp_rate = round((safe_w / decided) * 100) if decided > 0 else (100 if total_w == 0 else 0)

                frame_missing = sorted({g for w in stable_workers for g in w["violations"]})
                # Hide any flicker violation box sitting on a worker who is confirmed SAFE
                confirmed_items = []
                for it in res["items"]:
                    if it["label"] in ("no_helmet", "no_vest"):
                        gear = "Helmet" if it["label"] == "no_helmet" else "Vest"
                        inside_violator = any(
                            gear in w["violations"]
                            and is_inside_person(w["bbox"], it["bbox"], min_overlap=0.40, is_head_item=(gear == "Helmet"))
                            for w in stable_workers
                        )
                        if not inside_violator:
                            continue
                    confirmed_items.append(it)
                frame_status = "VIOLATION" if viol_w > 0 else ("SAFE" if safe_w > 0 else ("UNKNOWN" if total_w > 0 else "SAFE"))
                annotated = detector.render_frame(frame, stable_workers, confirmed_items)
                ok_jpg, jpg_buf = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
                res_stable = {
                    **res,
                    "status": frame_status,
                    "workers": stable_workers,
                    "missing_gear": frame_missing,
                    "violations": [f"Missing {g}" for g in frame_missing],
                    "summary": {
                        "total_workers": total_w,
                        "safe_workers": safe_w,
                        "violation_workers": viol_w,
                        "unknown_workers": unk_w,
                        "compliance_rate": comp_rate,
                    },
                    "annotated_bytes": jpg_buf.tobytes() if ok_jpg else res["annotated_bytes"],
                }

                if annotated.shape[1] != out_w or annotated.shape[0] != out_h:
                    annotated = cv2.resize(annotated, (out_w, out_h))
                writer.write(annotated)

                if frame_status == "VIOLATION":
                    violation_frames += 1
                    missing_set.update(frame_missing)
                if "Helmet" in frame_missing:
                    no_helmet_frames += 1
                if "Vest" in frame_missing:
                    no_vest_frames += 1

                # Prefer frames that clearly show the most workers + confirmed violations
                score = total_w * 4 + viol_w * 5 + len(frame_missing) * 2
                if score > best_score:
                    best_score = score
                    best_result = res_stable
                    best_raw_frame = frame.copy()
                    best_time_sec = round(frame_idx / src_fps, 1) if src_fps > 0 else 0.0

            frame_idx += 1

        cap.release()
        writer.release()
        writer = None
    finally:
        if writer is not None:
            writer.release()
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)

    if sampled_frames == 0 or best_result is None:
        raise HTTPException(status_code=400, detail="No frames could be read from the video.")

    status = "VIOLATION" if violation_frames > 0 else best_result["status"]
    missing_gear = sorted(missing_set)
    violations = [f"Missing {g}" for g in missing_gear]

    log_alerts_csv(
        file.filename or "upload.mp4",
        best_result["workers"],
        best_result["stray_violations"],
    )

    alert_sent = False
    alert_message = ""
    if send_alert and status == "VIOLATION":
        alert_sent, alert_message = telegram_bot.send_safety_alert(
            best_result["annotated_bytes"],
            violations,
            best_result["counts"],
        )

    ok_raw, raw_jpg = cv2.imencode(".jpg", best_raw_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    raw_keyframe_b64 = base64.b64encode(raw_jpg.tobytes()).decode("utf-8") if ok_raw else ""

    return {
        "status": status,
        "missing_gear": missing_gear,
        "violations": violations,
        "duration_sec": round(duration_sec, 1),
        "sampled_frames": sampled_frames,
        "violation_frames": violation_frames,
        "no_helmet_frames": no_helmet_frames,
        "no_vest_frames": no_vest_frames,
        "keyframe_time_sec": best_time_sec,
        "keyframe_counts": best_result["counts"],
        "summary": best_result["summary"],
        "keyframe_workers": best_result["workers"],
        "keyframe_b64": base64.b64encode(best_result["annotated_bytes"]).decode("utf-8"),
        "raw_keyframe_b64": raw_keyframe_b64,
        "alert_sent": alert_sent,
        "alert_message": alert_message,
        "video_filename": out_path.name,
        "video_url": f"/video-output/{out_path.name}",
        "video_mime": out_mime,
    }


@app.get("/video-output/{filename}")
def get_video_output(filename: str):
    """Serve a generated annotated video safely from outputs/videos/."""
    safe_name = Path(filename).name
    target = VIDEO_OUT_DIR / safe_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="Output video not found.")
    mime = "video/webm" if target.suffix.lower() == ".webm" else "video/mp4"
    return FileResponse(path=target, media_type=mime, filename=safe_name)


@app.post("/alert")
async def trigger_alert(
    file: UploadFile = File(...),
    conf: float = Form(0.28),
    violation_conf: float = Form(0.30),
    person_conf: float = Form(0.22),
    imgsz: int = Form(1280),
):
    if not detector.is_loaded:
        raise HTTPException(status_code=503, detail=f"Model not found at '{detector.model_path}'.")

    image = decode_image(await file.read())
    result = detector.detect(
        image,
        conf=conf,
        violation_conf=violation_conf,
        person_conf=person_conf,
        imgsz=imgsz,
    )
    sent, msg = telegram_bot.send_safety_alert(
        result["annotated_bytes"],
        result["violations"],
        result["counts"],
    )
    return {"alert_sent": sent, "alert_message": msg, "status": result["status"]}
