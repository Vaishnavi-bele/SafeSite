"""SafeSite — Clean, non-technical web interface for checking workplace safety in photos and videos."""

import base64
import csv
from datetime import datetime
import html
import os
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

API_URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
FRONTEND_LOG_PATH = Path("outputs/frontend_safety_log.csv")
SAMPLES = {
    "Sample: Compliant Workers": Path("samples/case1_compliant.jpg"),
    "Sample: Missing Safety Gear": Path("samples/case2_violation.jpg"),
}

st.set_page_config(
    page_title="SafeSite – Workplace Safety Checker",
    page_icon="🦺",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# --- Custom HTML/CSS Styling ---
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        max-width: 1120px;
    }
    .safesite-hero {
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
        color: #f8fafc;
        padding: 1.5rem 1.75rem;
        border-radius: 16px;
        margin-bottom: 1.25rem;
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: center;
        gap: 1rem;
        box-shadow: 0 8px 24px rgba(15, 23, 42, 0.14);
    }
    .safesite-hero h1 {
        margin: 0;
        font-size: 1.75rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        color: #ffffff;
    }
    .safesite-hero p {
        margin: 0.35rem 0 0 0;
        color: #cbd5e1;
        font-size: 0.98rem;
    }
    .status-pill {
        padding: 0.45rem 0.9rem;
        border-radius: 999px;
        font-size: 0.85rem;
        font-weight: 600;
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        white-space: nowrap;
    }
    .pill-ready {
        background: rgba(34, 197, 94, 0.18);
        color: #86efac;
        border: 1px solid rgba(34, 197, 94, 0.45);
    }
    .pill-offline {
        background: rgba(239, 68, 68, 0.18);
        color: #fca5a5;
        border: 1px solid rgba(239, 68, 68, 0.45);
    }
    .result-banner {
        padding: 1.15rem 1.35rem;
        border-radius: 14px;
        margin: 1rem 0 1.2rem 0;
        border-left: 6px solid;
    }
    .banner-safe {
        background: rgba(22, 163, 74, 0.10);
        border-color: #16a34a;
    }
    .banner-violation {
        background: rgba(220, 38, 38, 0.10);
        border-color: #dc2626;
    }
    .banner-unknown {
        background: rgba(217, 119, 6, 0.10);
        border-color: #d97706;
    }
    .result-banner-title {
        font-size: 1.15rem;
        font-weight: 700;
        margin-bottom: 0.25rem;
    }
    .result-banner-sub {
        font-size: 0.95rem;
        opacity: 0.92;
        margin: 0;
    }
    .metric-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
        gap: 0.85rem;
        margin: 0.75rem 0 1.25rem 0;
    }
    .metric-card {
        border: 1px solid rgba(148, 163, 184, 0.28);
        border-radius: 12px;
        padding: 0.9rem 1rem;
        background: rgba(148, 163, 184, 0.06);
    }
    .metric-label {
        font-size: 0.82rem;
        opacity: 0.78;
        margin-bottom: 0.25rem;
    }
    .metric-value {
        font-size: 1.55rem;
        font-weight: 700;
        line-height: 1.2;
    }
    .metric-danger {
        color: #dc2626;
    }
    .metric-ok {
        color: #16a34a;
    }
    .helper-box {
        border: 1px dashed rgba(148, 163, 184, 0.45);
        border-radius: 12px;
        padding: 1rem 1.2rem;
        margin-top: 0.5rem;
        opacity: 0.9;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def check_system_health() -> dict:
    """Check if the background safety service is online."""
    try:
        resp = requests.get(f"{API_URL}/health", timeout=3)
        resp.raise_for_status()
        data = resp.json()
        return {
            "online": True,
            "ready": bool(data.get("model_loaded")),
            "telegram_ready": bool(data.get("telegram_configured")),
        }
    except Exception:
        return {"online": False, "ready": False, "telegram_ready": False}


def save_frontend_log(
    file_name: str,
    check_type: str,
    status: str,
    workers_spotted: int,
    issues: list[str],
) -> None:
    """Append a plain-English safety check record to outputs/frontend_safety_log.csv."""
    FRONTEND_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_header = not FRONTEND_LOG_PATH.exists()
    now = datetime.now()

    friendly_status = {
        "SAFE": "Safe",
        "VIOLATION": "Safety Issue Found",
        "UNKNOWN": "Needs Closer Look",
    }.get(status, status)

    issue_text = "; ".join(issues) if issues else "None"

    with FRONTEND_LOG_PATH.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow([
                "Date",
                "Time",
                "File Checked",
                "Check Type",
                "Safety Result",
                "Workers Spotted",
                "Issues Found",
            ])
        writer.writerow([
            now.strftime("%Y-%m-%d"),
            now.strftime("%H:%M:%S"),
            file_name,
            check_type,
            friendly_status,
            workers_spotted,
            issue_text,
        ])


def load_frontend_logs() -> list[dict]:
    """Load saved safety check logs from outputs/frontend_safety_log.csv (newest first)."""
    if not FRONTEND_LOG_PATH.exists():
        return []
    with FRONTEND_LOG_PATH.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows[::-1]


def render_status_banner(status: str, issues: list[str], is_video: bool = False) -> None:
    """Render a clear, non-technical status banner."""
    if status == "SAFE":
        cls = "banner-safe"
        title = "✅ All Clear — Everyone Looks Safe"
        sub = (
            "No missing helmets or safety vests were spotted in the video."
            if is_video
            else "All spotted workers appear to be wearing a helmet and a safety vest."
        )
    elif status == "UNKNOWN":
        cls = "banner-unknown"
        title = "ℹ️ Needs a Closer Look"
        sub = "We could not clearly confirm both a helmet and a safety vest for every worker."
    else:
        cls = "banner-violation"
        title = "⚠️ Safety Issue Found"
        sub = (
            "Missing safety gear spotted: " + ", ".join(issues)
            if issues
            else "One or more workers may be missing required safety gear."
        )

    st.markdown(
        f"""
        <div class="result-banner {cls}">
            <div class="result-banner-title">{html.escape(title)}</div>
            <p class="result-banner-sub">{html.escape(sub)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_metric_cards(cards: list[tuple[str, int, str]]) -> None:
    """Render clean HTML/CSS summary cards."""
    items_html = []
    for label, value, tone in cards:
        val_cls = "metric-value"
        if tone == "danger" and value > 0:
            val_cls += " metric-danger"
        elif tone == "ok" and value > 0:
            val_cls += " metric-ok"
        items_html.append(
            f'<div class="metric-card">'
            f'<div class="metric-label">{html.escape(label)}</div>'
            f'<div class="{val_cls}">{value}</div>'
            f"</div>"
        )
    st.markdown(f'<div class="metric-grid">{"".join(items_html)}</div>', unsafe_allow_html=True)


def format_worker_rows(workers: list[dict]) -> list[dict]:
    """Convert backend worker records into plain-English rows without technical terms."""
    gear_labels = {"helmet": "Helmet", "vest": "Safety Vest"}
    status_labels = {
        "SAFE": "✅ Safe",
        "VIOLATION": "⚠️ Missing Gear",
        "UNKNOWN": "ℹ️ Unclear",
    }
    rows = []
    for w in workers:
        wearing = [gear_labels.get(item, item) for item in w.get("ppe_found", [])]
        issues = w.get("violations", [])
        rows.append({
            "Worker": f"Worker {w['worker_id']}",
            "Safety Status": status_labels.get(w["status"], w["status"]),
            "Wearing": ", ".join(wearing) if wearing else "Not clearly visible",
            "Issues Found": ", ".join(issues) if issues else "None",
        })
    return rows


# --- Health Check & Header ---
health = check_system_health()
pill_cls = "pill-ready" if health["ready"] else "pill-offline"
pill_text = "🟢 System Ready" if health["ready"] else "🔴 System Offline"

st.markdown(
    f"""
    <div class="safesite-hero">
        <div>
            <h1>🦺 SafeSite — Workplace Safety Checker</h1>
            <p>Upload a site photo or video to check if workers are wearing helmets and safety vests.</p>
        </div>
        <div class="status-pill {pill_cls}">{pill_text}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

if not health["online"]:
    st.warning(
        "The safety checking service is currently offline. Please make sure the SafeSite backend is running, then refresh this page."
    )

# --- Simple Sidebar Option ---
with st.sidebar:
    st.header("Team Notifications")
    auto_alert = st.checkbox(
        "Automatically notify the safety team when an issue is found",
        value=False,
        disabled=not health["telegram_ready"],
    )
    if health["telegram_ready"]:
        st.caption("Telegram notifications are connected and ready.")
    else:
        st.caption("Telegram notifications are not set up yet.")

# --- Main Tabs ---
tab_photo, tab_video, tab_logs = st.tabs(["📷 Check a Photo", "🎥 Check a Video", "📋 Safety Log (CSV)"])

# ========================
# TAB 1: CHECK A PHOTO
# ========================
with tab_photo:
    source_choice = st.radio(
        "Choose how you want to provide a photo:",
        ["Upload my own photo", *SAMPLES.keys()],
        horizontal=True,
    )

    image_bytes = None
    filename = "site_photo.jpg"

    if source_choice == "Upload my own photo":
        uploaded_img = st.file_uploader(
            "Select a construction site photo (JPG or PNG)",
            type=["jpg", "jpeg", "png"],
        )
        if uploaded_img:
            image_bytes = uploaded_img.read()
            filename = uploaded_img.name
    else:
        sample_path = SAMPLES[source_choice]
        if sample_path.exists():
            image_bytes = sample_path.read_bytes()
            filename = sample_path.name
        else:
            st.warning("This sample photo could not be found.")

    if image_bytes:
        col_orig, col_res = st.columns(2)
        with col_orig:
            st.subheader("Original Photo")
            st.image(image_bytes, use_container_width=True)

        if st.button("Check Photo for Safety", type="primary", disabled=not health["ready"]):
            with st.spinner("Checking photo for helmets and safety vests..."):
                try:
                    resp = requests.post(
                        f"{API_URL}/detect",
                        files={"file": (filename, image_bytes, "image/jpeg")},
                        data={"send_alert": str(auto_alert).lower()},
                        timeout=60,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    st.session_state["photo_result"] = data
                    st.session_state["photo_name"] = filename
                    st.session_state["photo_bytes"] = image_bytes

                    save_frontend_log(
                        file_name=filename,
                        check_type="Photo",
                        status=data["status"],
                        workers_spotted=data["counts"].get("Person", 0),
                        issues=data.get("violations", []),
                    )
                except Exception:
                    st.error("We couldn't complete the safety check right now. Please try again.")

        result = st.session_state.get("photo_result")
        if result and st.session_state.get("photo_name") == filename:
            with col_res:
                st.subheader("Checked Photo")
                annotated = base64.b64decode(result["annotated_image_b64"])
                st.image(annotated, use_container_width=True)

            render_status_banner(result["status"], result.get("violations", []), is_video=False)

            if result.get("alert_message"):
                if result.get("alert_sent"):
                    st.info("Safety team has been notified on Telegram.")
                else:
                    st.warning(f"Could not send notification: {result['alert_message']}")

            c = result["counts"]
            render_metric_cards([
                ("Workers Spotted", c.get("Person", 0), "neutral"),
                ("Wearing Helmet", c.get("helmet", 0), "ok"),
                ("Wearing Vest", c.get("vest", 0), "ok"),
                ("Missing Helmet", c.get("no_helmet", 0), "danger"),
                ("Missing Vest", c.get("no_vest", 0), "danger"),
            ])

            if result.get("workers"):
                st.subheader("Worker-by-Worker Summary")
                st.dataframe(
                    format_worker_rows(result["workers"]),
                    use_container_width=True,
                    hide_index=True,
                )

            if result["status"] == "VIOLATION" and health["telegram_ready"]:
                if st.button("📢 Notify Safety Team on Telegram", key="photo_alert_btn"):
                    with st.spinner("Sending photo alert to safety team..."):
                        try:
                            r = requests.post(
                                f"{API_URL}/alert",
                                files={"file": (filename, image_bytes, "image/jpeg")},
                                timeout=30,
                            ).json()
                            if r.get("alert_sent"):
                                st.success("Alert sent to the safety team.")
                            else:
                                st.warning(r.get("alert_message", "Could not send alert."))
                        except Exception:
                            st.error("Failed to send the notification. Please try again.")
    else:
        st.markdown(
            '<div class="helper-box">Choose a photo above (or pick a sample photo) to start a safety check.</div>',
            unsafe_allow_html=True,
        )

# ========================
# TAB 2: CHECK A VIDEO
# ========================
with tab_video:
    uploaded_vid = st.file_uploader(
        "Select a construction site video (MP4, MOV, AVI, or MKV)",
        type=["mp4", "mov", "avi", "mkv"],
    )

    if uploaded_vid:
        video_bytes = uploaded_vid.read()
        vname = uploaded_vid.name

        col_vid, col_frame = st.columns(2)
        with col_vid:
            st.subheader("Uploaded Video")
            st.video(video_bytes)

        if st.button("Check Video for Safety", type="primary", disabled=not health["ready"]):
            with st.spinner("Reviewing video moments for helmets and safety vests..."):
                try:
                    resp = requests.post(
                        f"{API_URL}/detect-video",
                        files={"file": (vname, video_bytes, "video/mp4")},
                        data={"send_alert": str(auto_alert).lower()},
                        timeout=180,
                    )
                    resp.raise_for_status()
                    vdata = resp.json()
                    st.session_state["video_result"] = vdata
                    st.session_state["video_name"] = vname

                    save_frontend_log(
                        file_name=vname,
                        check_type="Video",
                        status=vdata["status"],
                        workers_spotted=vdata.get("keyframe_counts", {}).get("Person", 0),
                        issues=vdata.get("violations", []),
                    )
                except Exception:
                    st.error("We couldn't finish checking this video. Please try again.")

        vres = st.session_state.get("video_result")
        if vres and st.session_state.get("video_name") == vname:
            with col_frame:
                st.subheader("Key Moment Checked")
                st.image(base64.b64decode(vres["keyframe_b64"]), use_container_width=True)

            render_status_banner(vres["status"], vres.get("violations", []), is_video=True)

            if vres.get("alert_message"):
                if vres.get("alert_sent"):
                    st.info("Safety team has been notified on Telegram.")
                else:
                    st.warning(f"Could not send notification: {vres['alert_message']}")

            render_metric_cards([
                ("Moments Checked", vres.get("sampled_frames", 0), "neutral"),
                ("Moments with Issues", vres.get("violation_frames", 0), "danger"),
                ("Missing Helmet Moments", vres.get("no_helmet_frames", 0), "danger"),
                ("Missing Vest Moments", vres.get("no_vest_frames", 0), "danger"),
            ])

            if vres["status"] == "VIOLATION" and vres.get("raw_keyframe_b64") and health["telegram_ready"]:
                if st.button("📢 Notify Safety Team on Telegram", key="video_alert_btn"):
                    with st.spinner("Sending keyframe alert to safety team..."):
                        try:
                            raw_bytes = base64.b64decode(vres["raw_keyframe_b64"])
                            r = requests.post(
                                f"{API_URL}/alert",
                                files={"file": ("keyframe.jpg", raw_bytes, "image/jpeg")},
                                timeout=30,
                            ).json()
                            if r.get("alert_sent"):
                                st.success("Alert sent to the safety team.")
                            else:
                                st.warning(r.get("alert_message", "Could not send alert."))
                        except Exception:
                            st.error("Failed to send the notification. Please try again.")
    else:
        st.markdown(
            '<div class="helper-box">Upload a short site video above to check for missing helmets and safety vests.</div>',
            unsafe_allow_html=True,
        )

# ========================
# TAB 3: SAFETY LOG (CSV)
# ========================
with tab_logs:
    st.subheader("Saved Safety Check History")
    st.caption(f"Every photo and video check is automatically saved to `{FRONTEND_LOG_PATH}`.")

    log_rows = load_frontend_logs()
    if log_rows:
        csv_bytes = FRONTEND_LOG_PATH.read_bytes()
        st.download_button(
            label="⬇️ Download Safety Log (CSV)",
            data=csv_bytes,
            file_name="safesite_safety_log.csv",
            mime="text/csv",
            type="primary",
        )
        st.dataframe(log_rows, use_container_width=True, hide_index=True)
    else:
        st.info("No checks recorded yet. Check a photo or video to create your first CSV log entry.")
