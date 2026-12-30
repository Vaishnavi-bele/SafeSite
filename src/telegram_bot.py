"""Simple Telegram Bot helper using the official Bot HTTP API."""

import os
import requests
from dotenv import load_dotenv

load_dotenv()


def is_configured() -> bool:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "9238690411:AAHpVv764Ztely12qOQDThddbGdsEUn0xR8")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "-5385077720")
    return bool(token and chat_id and "your_" not in token and "your_" not in chat_id)


def send_safety_alert(image_bytes: bytes, violations: list[str], counts: dict) -> tuple[bool, str]:
    """Send an annotated violation image and summary message to a Telegram group."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "9238690411:AAHpVv764Ztely12qOQDThddbGdsEUn0xR8")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "-5385077720")

    if not is_configured():
        return False, "Telegram not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env"

    violation_text = "\n".join(f"• {v}" for v in violations) if violations else "• PPE violation detected"
    caption = (
        "🚨 SafeSite Safety Alert!\n"
        f"Workers detected: {counts.get('Person', 0)}\n"
        f"Helmets: {counts.get('helmet', 0)} | Vests: {counts.get('vest', 0)}\n\n"
        f"Violations:\n{violation_text}"
    )

    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    try:
        resp = requests.post(
            url,
            data={"chat_id": chat_id, "caption": caption},
            files={"photo": ("safesite_alert.jpg", image_bytes, "image/jpeg")},
            timeout=15,
        )
        if resp.ok:
            return True, "Alert sent to Telegram group."
        return False, f"Telegram API error ({resp.status_code}): {resp.text}"
    except requests.RequestException as exc:
        return False, f"Failed to reach Telegram: {exc}"
