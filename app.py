import os
import random
import logging
from concurrent.futures import ThreadPoolExecutor
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

# Render Environment Variable se comma-separated 30 tokens load karein
RAW_TOKENS = os.environ.get("BOT_TOKENS", "")
BOT_TOKENS = [t.strip() for t in RAW_TOKENS.split(",") if t.strip()]

if not BOT_TOKENS:
    raise RuntimeError("BOT_TOKENS environment variable missing or empty!")

MAIN_TOKEN = BOT_TOKENS[0]
SECRET = os.environ["WEBHOOK_SECRET"]
WEBHOOK_URL = os.environ["RENDER_EXTERNAL_URL"].rstrip("/") + "/webhook"

EMOJIS = [
    "👍", "❤️", "🔥", "🥰", "👏",
    "😁", "🤔", "🤯", "😱", "🎉",
    "🤩", "🙏", "👌", "🕊", "💯",
    "🤣", "😍", "⚡", "💔", "😢",
    "💋", "😘", "🌚", "🍓", "🏆",
    "💩", "🤡", "👻", "🐳", "❤️‍🔥"
]

executor = ThreadPoolExecutor(max_workers=30)

def telegram_request(token, method, data):
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/{method}",
            json=data,
            timeout=10
        )
        result = r.json()
        if not result.get("ok"):
            logging.warning("%s failed (%s...): %s", method, token[:10], result)
        return result
    except Exception:
        logging.exception("Telegram API error (%s...)", token[:10])
        return {}

def react_with_bot(token, chat_id, message_id):
    emoji = random.choice(EMOJIS)
    telegram_request(token, "setMessageReaction", {
        "chat_id": chat_id,
        "message_id": message_id,
        "reaction": [{"type": "emoji", "emoji": emoji}],
        "is_big": False
    })

def setup_webhook():
    # Webhook sirf Main Bot (1st token) par set hoga
    res = telegram_request(MAIN_TOKEN, "setWebhook", {
        "url": WEBHOOK_URL,
        "secret_token": SECRET,
        "allowed_updates": ["message", "channel_post"]
    })
    logging.info("Webhook setup: %s", res)

@app.route("/")
def home():
    return f"Bot is running with {len(BOT_TOKENS)} bots!"

@app.route("/webhook", methods=["POST"])
def webhook():
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != SECRET:
        return jsonify({"ok": False}), 403

    update = request.json or {}
    post = update.get("channel_post") or update.get("message")

    if not post:
        return jsonify({"ok": True})

    chat_id = post["chat"]["id"]
    text = post.get("text", "")

    if text.startswith("/start"):
        telegram_request(MAIN_TOKEN, "sendMessage", {
            "chat_id": chat_id,
            "text": f"Bot is active! 🔥 ({len(BOT_TOKENS)} bots connected)"
        })
        return jsonify({"ok": True})

    message_id = post["message_id"]

    # Sabhi 30 bots ek saath parallel mein react karenge
    futures = [
        executor.submit(react_with_bot, token, chat_id, message_id)
        for token in BOT_TOKENS
    ]
    for f in futures:
        f.result()

    return jsonify({"ok": True})

setup_webhook()
