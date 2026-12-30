# SafeSite – AI-Based Construction Safety Monitoring System

SafeSite checks construction site **photos and videos** to verify whether workers are wearing **helmets** and **safety vests**, logs every check to **CSV**, and can send instant **Telegram** alerts when safety gear is missing.

- **Non-Technical Web UI (`src/app.py`)**: Clean, HTML/CSS-styled dashboard where users simply upload a photo or video, see plain-English safety results, and download their CSV safety log—without any raw detection tables or technical jargon.
- **Technical Architecture (`docs/ARCHITECTURE.md`)**: Detailed breakdown of every component from backend (dataset, YOLO11s training, FastAPI, per-worker matching, Telegram bot, CLI tests) to front-end. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Project Structure

```text
safesite/
├── src/
│   ├── api.py              # FastAPI backend (/health, /detect, /detect-video, /alert, /alerts)
│   ├── app.py              # Clean Streamlit + HTML/CSS frontend for non-technical users
│   ├── detector.py         # YOLO inference, per-worker PPE matching & backend CSV logging
│   └── telegram_bot.py     # Send violation photo alerts to a Telegram group
├── scripts/
│   ├── data.yaml           # 5-class YOLO dataset configuration
│   └── train.py            # Train YOLO11s and save models/best.pt
├── tests/
│   ├── test_cases.py       # End-to-end image test cases (compliant vs violation)
│   └── test_videos.py      # End-to-end video test runner
├── docs/
│   ├── ARCHITECTURE.md     # Full technical documentation (backend to front-end)
│   └── WINDOWS_SETUP.md    # Windows setup & run guide
├── models/best.pt          # Trained 5-class YOLO11s weights
├── samples/                # Sample images and videos for testing
├── .env.example            # Example environment variables
├── .gitignore
├── README.md
└── requirements.txt        # Python dependencies
```

---

## 1. Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project root if you want Telegram alerts or a custom API URL:

```env
API_URL=http://localhost:8000
TELEGRAM_BOT_TOKEN=your_bot_token_here
TELEGRAM_CHAT_ID=your_group_chat_token_id
```

---

## 2. Run Backend & Frontend

Open **two terminals** (both with `.venv` activated):

**Terminal 1 – Backend (FastAPI):**
```bash
uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 – Frontend (Streamlit):**
```bash
streamlit run src/app.py
```

Open `http://localhost:8501` in your browser to use the **Workplace Safety Checker**.

---

## 3. CSV Safety Logs

- **Frontend Log (`outputs/frontend_safety_log.csv`)**: Automatically records every photo and video check in plain English (`Date`, `Time`, `File Checked`, `Check Type`, `Safety Result`, `Workers Spotted`, `Issues Found`) and can be downloaded directly from the **Safety Log (CSV)** tab in the UI.
- **Backend Alert Log (`outputs/safety_alerts.csv`)**: Records granular per-worker status rows from the API and test scripts.

---

## 4. Training & Testing (Developer Commands)

- **Train the YOLO11s model** (saves weights to `models/best.pt`):
  ```bash
  python scripts/train.py
  ```
- **Run image test cases** (`samples/case1_compliant.jpg` → `SAFE`, `samples/case2_violation.jpg` → `VIOLATION`):
  ```bash
  python tests/test_cases.py
  ```
- **Run video test suite** (processes videos in `samples/videos/` and saves annotated outputs to `outputs/videos/`):
  ```bash
  python tests/test_videos.py
  ```

---

## 5. Telegram Group Alerts

1. Open Telegram, search for **@BotFather**, send `/newbot`, and copy the **Bot Token**.
2. Create a Telegram group and **add your bot** to the group.
3. Send a message in the group, then visit `https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getUpdates` to copy the negative group `"id"`.
4. Add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` to `.env` and restart FastAPI.

---

## 6. Deployment

- **Backend (FastAPI)**: Deploy on Render, Railway, or any Python host with `uvicorn src.api:app --host 0.0.0.0 --port 8000`. Include `models/best.pt` and set `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` as environment variables.
- **Frontend (Streamlit)**: Deploy `src/app.py` on Streamlit Community Cloud (`streamlit run src/app.py --server.port=8501 --server.address=0.0.0.0`) and set `API_URL` to your deployed FastAPI URL.
