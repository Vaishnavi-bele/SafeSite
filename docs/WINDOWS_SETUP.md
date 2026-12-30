# SafeSite — Windows Setup & Run Guide

## Option 1: One-Click Launcher (Easiest)

1. Install **Python 3.10+** from https://www.python.org/downloads/ (check **"Add Python to PATH"** during installation).
2. Make sure the `models\best.pt` file is inside the `safesite` folder.
3. Double-click **`run_windows.bat`**.
   - First run will automatically create `.venv` and install all packages from `requirements.txt`.
   - Two windows will open (Backend + Frontend).
4. Open **`http://localhost:8501`** in your browser.

---

## Option 2: Manual Commands (PowerShell)

### 1. First-Time Setup
```powershell
cd safesite
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

*(If PowerShell blocks `Activate.ps1`, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first, or use Command Prompt with `.venv\Scripts\activate.bat`.)*

### 2. (Optional) Telegram Alerts
Create a `.env` file in the `safesite` folder:
```env
API_URL=http://localhost:8000
TELEGRAM_BOT_TOKEN=your_bot_token_here
TELEGRAM_CHAT_ID=-1001234567890
```

### 3. Run the App (2 Terminals)

**Terminal 1 — Backend:**
```powershell
cd safesite
.venv\Scripts\Activate.ps1
uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 — Frontend:**
```powershell
cd safesite
.venv\Scripts\Activate.ps1
streamlit run src/app.py
```

Open **`http://localhost:8501`** in your browser.

### 4. (Optional) Quick Verification
```powershell
python tests/test_cases.py
```
