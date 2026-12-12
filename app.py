
import os
import random
import logging
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

TOKEN = os.environ["BOT_TOKEN"]
SECRET = os.environ["WEBHOOK_SECRET"]
WEBHOOK_URL = os.environ["RENDER_EXTERNAL_URL"].rstrip("/") + "/webhook"

API = f"https://api.telegram.org/bot{TOKEN}"

EMOJIS = [
    "👍", "❤️", "🔥", "🥰", "👏",
    "😁", "🤔", "🤯", "😱", "🎉",
    "🤩", "🙏", "👌", "🕊", "💯",
    "🤣", "😍", "⚡", "💔", "😢",
    "💋", "😘", "🌚", "🍓", "🏆",
    "💩", "🤡", "👻", "🐳", "❤️‍🔥"
]

def telegram_request(method, data):
    try:
        r = requests.post(
            f"{API}/{method}",
            json=data,
            timeout=15
        )
        result = r.json()
        logging.info("%s: %s", method, result)
        return result
    except Exception:
        logging.exception("Telegram API error")
        return {}

def setup_webhook():
    telegram_request("setWebhook", {
        "url": WEBHOOK_URL,
        "secret_token": SECRET,
        "allowed_updates": ["message", "channel_post"]
    })

@app.route("/")
def home():
    return "Bot is running!"

@app.route("/webhook", methods=["POST"])
def webhook():
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != SECRET:
        return jsonify({"ok": False}), 403

    update = request.json or {}

    post = update.get("channel_post") or update.get("message")

    if not post:
        return jsonify({"ok": True})

    text = post.get("text", "")

    if text.startswith("/start"):
        telegram_request("sendMessage", {
            "chat_id": post["chat"]["id"],
            "text": "Bot is active! 🔥"
        })
        return jsonify({"ok": True})

    chat_id = post["chat"]["id"]
    message_id = post["message_id"]

    selected = random.sample(EMOJIS, 11)

    for emoji in selected:
        telegram_request("setMessageReaction", {
            "chat_id": chat_id,
            "message_id": message_id,
            "reaction": [{"type": "emoji", "emoji": emoji}],
            "is_big": False
        })

    return jsonify({"ok": True})

setup_webhook()
