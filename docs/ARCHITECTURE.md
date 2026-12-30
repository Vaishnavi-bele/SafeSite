# SafeSite — Technical Architecture & Component Guide

This document explains every technical component of **SafeSite**, ordered from the **backend** (data, training, inference engine, alerting, API server, and testing) to the **front-end** (non-technical web interface and CSV logging).

---

## High-Level Data Flow

```text
[Site Photo / Video]
        │
        ▼
[app.py (Streamlit Frontend)] ──(HTTP multipart POST)──▶ [api.py (FastAPI Backend)]
        │                                                       │
        │                                                       ▼
        │                                             [detector.py (SafetyDetector)]
        │                                               ├── YOLO11s (models/best.pt)
        │                                               ├── Per-worker overlap matching
        │                                               ├── Annotated JPEG rendering
        │                                               └── Backend CSV: outputs/safety_alerts.csv
        │                                                       │
        │                                                       ▼ (optional / on violation)
        │                                             [telegram_bot.py (Telegram Bot API)]
        │
        ▼
[outputs/frontend_safety_log.csv + Plain-English UI]
```

---

## 1. Dataset & Model Training (Backend ML Pipeline)

### `data.yaml`
Defines the 5-class YOLO dataset configuration under `dataset_5class`:
- **Train split**: `train_oversampled.txt` (oversamples images containing `no_helmet` or `no_vest` 2x to address class imbalance).
- **Validation split**: `images/val` (untouched so precision, recall, and mAP metrics remain unbiased).
- **Classes (`names`)**:
  - `0`: `helmet`
  - `1`: `vest`
  - `2`: `Person`
  - `3`: `no_helmet`
  - `4`: `no_vest`

### `train.py`
Trains the object detection model and exports the best weights:
- **`pick_device()`**: Automatically selects CUDA (`"0"`), Apple Silicon (`"mps"`), or `"cpu"`.
- **Base model**: `yolo11s.pt` (chosen over `yolo11n.pt` for better small-head feature extraction).
- **Key hyperparameters**:
  - `epochs=50`, `patience=15`, `imgsz=800`, `batch=8`
  - `cos_lr=True`, `cls=0.8`, `scale=0.5`, `erasing=0.15` (kept low so small `no_helmet` heads are preserved), `mosaic=1.0`, `close_mosaic=10`, `cache=True`, `seed=42`
  - Saves training artifacts to `safesite_runs/yolo11s_5cls_800/` and copies `weights/best.pt` to `models/best.pt`.
- **Validation**: Runs `best_model.val()` twice on `data.yaml` (`imgsz=800`): once at the standard F1-optimal threshold and once at `conf=0.20` to measure high-recall violation performance.

---

## 2. Core Detection Engine (`detector.py`)

`detector.py` encapsulates YOLO inference, per-worker PPE association, image annotation, and backend CSV logging.

### Class Constants
- `TARGET_CLASSES`: Maps class IDs `0–4` to `helmet`, `vest`, `Person`, `no_helmet`, `no_vest`.
- `VIOLATION_CLASSES`: Maps `no_helmet` → `"Missing Helmet"` and `no_vest` → `"Missing Safety Vest"`.
- `ALERT_LOG_PATH`: `outputs/safety_alerts.csv`.
- `COLORS`: BGR bounding box colors (Green for `helmet`/`vest`/`SAFE`, Blue for `Person`, Red for `no_helmet`/`no_vest`/`VIOLATION`, Orange for `UNKNOWN`).

### `SafetyDetector`
- **`__init__(model_path=None)`**: Loads `models/best.pt` (or `MODEL_PATH` env var) via `ultralytics.YOLO` if the file exists, and builds `self.class_map` from `self.model.names`.
- **`detect(image_bgr, conf=0.30, violation_conf=0.20, imgsz=800)`**:
  1. Runs `self.model.predict(source=image_bgr, conf=min(conf, violation_conf), imgsz=imgsz, verbose=False)`.
  2. Applies dual-threshold filtering: `violation_conf` (`0.20`) for `no_helmet` / `no_vest` to maximize recall, and `conf` (`0.30`) for `Person`, `helmet`, `vest`.
  3. Separates detections into `persons` and PPE/violation `items`.
  4. **Per-worker matching (`is_inside_person`)**: Checks if at least `min_overlap=0.50` of an item's bounding box area falls inside a `Person` bounding box:
     - If any violation item (`no_helmet` / `no_vest`) is inside the person box → worker status is `"VIOLATION"`.
     - Else if both `helmet` and `vest` are inside → `"SAFE"`.
     - Else → `"UNKNOWN"`.
  5. Collects `stray_violations` for any `no_helmet` / `no_vest` box not matched to a `Person`.
  6. Draws bounding boxes and labels onto a copy of the image and encodes it as JPEG (`annotated_bytes`).
  7. Computes `overall_status`: `"VIOLATION"` if any worker has a violation or `stray_violations` is non-empty; `"SAFE"` if any worker is safe (or no workers detected); `"UNKNOWN"` otherwise.

### Backend CSV Logging
- **`log_alerts_csv(image_name, workers, stray_violations)`**: Appends rows to `outputs/safety_alerts.csv` with columns:
  `Timestamp, Image, Worker ID, Status, Violations`
- **`read_recent_alerts(limit=20)`**: Reads and returns the most recent rows (newest first).

---

## 3. Telegram Alerting (`telegram_bot.py`)

Sends violation snapshots to a configured Telegram group via the Telegram Bot HTTP API:
- **`is_configured()`**: Checks `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` from environment / `.env`.
- **`send_safety_alert(image_bytes, violations, counts)`**: Posts the annotated JPEG image and a formatted caption (worker count, helmet/vest counts, and bulleted violations) to `https://api.telegram.org/bot<TOKEN>/sendPhoto`.

---

## 4. FastAPI Backend (`api.py`)

Exposes the detection, video processing, logging, and alerting services over HTTP (`FastAPI`, title `"SafeSite API"`, version `"1.2.0"`, CORS enabled for all origins).

| Method | Endpoint | Purpose | Key Parameters / Behavior |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Service & model readiness | Returns `status`, `model_loaded`, `model_path`, `telegram_configured`. |
| `GET` | `/alerts` | Fetch backend CSV log | Query param `limit` (default `20`); calls `read_recent_alerts(limit)`. |
| `POST` | `/detect` | Single-image PPE check | Multipart `file`, form fields `conf` (`0.30`), `violation_conf` (`0.20`), `send_alert` (`False`). Calls `detector.detect()`, logs to `outputs/safety_alerts.csv`, optionally sends Telegram alert, and returns `status`, `counts`, `workers`, `violations`, `detections`, `alert_sent`, `alert_message`, and `annotated_image_b64`. |
| `POST` | `/detect-video` | Video PPE check | Multipart `file`, form fields `conf` (`0.30`), `violation_conf` (`0.20`), `sample_fps` (`2.0`), `send_alert` (`False`). Writes upload to a temporary file, samples frames at `sample_fps` via `cv2.VideoCapture`, tracks `violation_frames`, `no_helmet_frames`, and `no_vest_frames`, selects the highest-risk keyframe (`no_helmet * 5 + no_vest * 4 + Person`), logs to `outputs/safety_alerts.csv`, and returns summary metrics plus `keyframe_b64` and `raw_keyframe_b64`. |
| `POST` | `/alert` | Manual Telegram alert | Multipart `file`, `conf` (`0.30`), `violation_conf` (`0.20`). Runs `detector.detect()` and sends the annotated image via `telegram_bot.send_safety_alert()`. |

---

## 5. Testing Scripts (CLI)

- **`test_cases.py`**: Runs end-to-end checks on `samples/case1_compliant.jpg` (expects `SAFE`) and `samples/case2_violation.jpg` (expects `VIOLATION`), writes annotated images to `outputs/`, updates `outputs/safety_alerts.csv`, and exits with code `1` if either case fails.
- **`test_videos.py`**: Processes `.mp4` files in `samples/videos/` at `SAMPLE_FPS = 2.0`, requires `CONFIRM_FRAMES = 2` consecutive violation frames with `ALERT_COOLDOWN_SEC = 30.0`, and writes annotated `.mp4` videos and `_keyframe.jpg` snapshots to `outputs/videos/`.

---

## 6. Front-End (`app.py`)

`app.py` is a **Streamlit** web application styled with custom **HTML/CSS** designed specifically for **non-technical users** (site supervisors and safety officers).

### Design Choices for Non-Technical Usability
- **No raw technical output**: Raw YOLO bounding-box coordinates, confidence floats, class IDs (`no_helmet`, `no_vest`), model thresholds (`conf`, `violation_conf`, `sample_fps`), and API URLs are intentionally hidden from the UI.
- **Custom HTML/CSS components**:
  - `.safesite-hero` header with a plain-English status pill (`🟢 System Ready` / `🔴 System Offline`).
  - `.result-banner` semantic status cards (`All Clear`, `Safety Issue Found`, `Needs a Closer Look`).
  - `.metric-grid` / `.metric-card` summary cards with plain labels (`Workers Spotted`, `Wearing Helmet`, `Wearing Vest`, `Missing Helmet`, `Missing Vest` for photos; `Moments Checked`, `Moments with Issues`, `Missing Helmet Moments`, `Missing Vest Moments` for videos).
- **Three-tab workflow**:
  1. **📷 Check a Photo**: Upload JPG/PNG or pick a sample image, view Original vs Checked Photo side-by-side, read the Worker-by-Worker Summary (`Worker 1`, `✅ Safe` / `⚠️ Missing Gear`), and optionally notify the safety team on Telegram.
  2. **🎥 Check a Video**: Upload MP4/MOV/AVI/MKV, view Uploaded Video vs Key Moment Checked, and review video-level safety counts.
  3. **📋 Safety Log (CSV)**: Displays the front-end safety check history in plain English and provides a **Download Safety Log (CSV)** button.

### Front-End CSV Logging
- Every photo or video check run through `app.py` calls `save_frontend_log()`, which appends a plain-English row to `outputs/frontend_safety_log.csv` with columns:
  `Date, Time, File Checked, Check Type, Safety Result, Workers Spotted, Issues Found`
- Meanwhile, the backend (`api.py`) continues to record granular per-worker rows in `outputs/safety_alerts.csv`.

---

## 7. Deployment & Environment

- **`requirements.txt`**: Pins dependencies (`ultralytics`, `opencv-python-headless`, `fastapi`, `uvicorn`, `python-multipart`, `streamlit`, `requests`, `pillow`, `python-dotenv`).
- **Environment variables (`.env`)**:
  - `API_URL`: Backend base URL used by `app.py` (defaults to `http://localhost:8000`).
  - `MODEL_PATH`: Override path for YOLO weights (defaults to `models/best.pt`).
  - `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID`: Credentials for Telegram group alerts.
