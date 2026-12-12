import os
import random
import logging
from concurrent.futures import ThreadPoolExecutor
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)


def load_tokens():
    tokens = []
    single = os.environ.get("BOT_TOKEN", "").strip().strip('"').strip("'")
    if single:
        tokens.append(single)

    multi = os.environ.get("BOT_TOKENS", "")
    for item in multi.replace("\n", ",").replace(";", ",").split(","):
        cleaned = item.strip().strip('"').strip("'")
        if cleaned and cleaned not in tokens:
            tokens.append(cleaned)

    for i in range(1, 35):
        numbered = os.environ.get(f"BOT_TOKEN_{i}", "").strip().strip('"').strip("'")
        if numbered and numbered not in tokens:
            tokens.append(numbered)

    return tokens


BOT_TOKENS = load_tokens()
MAIN_TOKEN = BOT_TOKENS[0] if BOT_TOKENS else ""
SECRET = os.environ.get("WEBHOOK_SECRET", "").strip()
BASE_URL = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
WEBHOOK_URL = f"{BASE_URL}/webhook" if BASE_URL else ""

EMOJIS = [
    "👍", "❤️", "🔥", "🥰", "👏",
    "😁", "🤔", "🤯", "😱", "🎉",
    "🤩", "🙏", "👌", "🕊", "💯",
    "🤣", "😍", "⚡", "💔", "😢",
    "💋", "😘", "🌚", "🍓", "🏆",
    "💩", "🤡", "👻", "🐳", "❤️‍🔥"
]

executor = ThreadPoolExecutor(max_workers=max(1, len(BOT_TOKENS)))


def telegram_request(token, method, data):
    if not token:
        return {}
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
        logging.exception("Telegram API error")
        return {}


def react_with_bot(token, chat_id, message_id, emoji):
    telegram_request(token, "setMessageReaction", {
        "chat_id": chat_id,
        "message_id": message_id,
        "reaction": [{"type": "emoji", "emoji": emoji}],
        "is_big": False
    })


def setup_webhook():
    if not MAIN_TOKEN or not WEBHOOK_URL:
        logging.error("Missing MAIN_TOKEN or RENDER_EXTERNAL_URL")
        return
    payload = {
        "url": WEBHOOK_URL,
        "allowed_updates": ["message", "channel_post"]
    }
    if SECRET:
        payload["secret_token"] = SECRET
    res = telegram_request(MAIN_TOKEN, "setWebhook", payload)
    logging.info("Webhook setup: %s", res)


@app.route("/")
def home():
    if not BOT_TOKENS:
        return "Error: BOT_TOKEN / BOT_TOKENS missing in Render Environment!", 500
    return f"Bot is running! Connected bots: {len(BOT_TOKENS)}"


@app.route("/webhook", methods=["POST"])
def webhook():
    if SECRET and request.headers.get("X-Telegram-Bot-Api-Secret-Token") != SECRET:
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
    emoji_pool = random.sample(EMOJIS, min(11, len(EMOJIS)))

    futures = [
        executor.submit(react_with_bot, token, chat_id, message_id, random.choice(emoji_pool))
        for token in BOT_TOKENS
    ]
    for f in futures:
        f.result()

    return jsonify({"ok": True})


setup_webhook()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
    
