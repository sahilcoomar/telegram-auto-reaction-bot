
import os
import random
import logging
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

TOKEN = os.environ["BOT_TOKEN"]
SECRET = os.environ["WEBHOOK_SECRET"]
WEBHOOK_URL = os.environ["RENDER_EXTERNAL_URL"].rstrip("/") + "/webhook"

API = f"https://api.telegram.org/bot{TOKEN}"

EMOJIS = [
    "❤️", "🔥", "😍", "🥰", "😘",
    "👍", "👏", "😁", "😂", "🤣",
    "😎", "🤩", "🥳", "💯", "✨",
    "🎉", "🙏", "💖", "💕", "🌹",
    "⚡", "💥", "🚀", "🌟", "😊",
    "😇", "🤗", "🙌", "💪", "🫶"
]

logging.basicConfig(level=logging.INFO)


def setup_webhook():
    r = requests.post(
        f"{API}/setWebhook",
        json={
            "url": WEBHOOK_URL,
            "secret_token": SECRET,
            "allowed_updates": ["channel_post"]
        },
        timeout=20
    )
    r.raise_for_status()

    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(data)

    logging.info("Webhook successfully configured")


@app.route("/", methods=["GET"])
def home():
    return "Telegram Auto Reaction Bot is LIVE!"


@app.route("/webhook", methods=["POST"])
def webhook():
    if request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token"
    ) != SECRET:
        return jsonify({"error": "Unauthorized"}), 403

    update = request.get_json(silent=True) or {}
    post = update.get("channel_post")

    if post:
        emoji = random.choice(EMOJIS)

        try:
            r = requests.post(
                f"{API}/setMessageReaction",
                json={
                    "chat_id": post["chat"]["id"],
                    "message_id": post["message_id"],
                    "reaction": [
                        {"type": "emoji", "emoji": emoji}
                    ]
                },
                timeout=20
            )

            r.raise_for_status()
            result = r.json()

            if result.get("ok"):
                logging.info("Reaction added: %s", emoji)
            else:
                logging.error("Telegram API error: %s", result)

        except requests.RequestException:
            logging.exception("Reaction failed")

    return jsonify({"ok": True})


setup_webhook()
