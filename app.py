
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
logger = logging.getLogger(__name__)


def telegram_api(method, data):
    r = requests.post(
        f"{API}/{method}",
        json=data,
        timeout=20
    )
    r.raise_for_status()

    result = r.json()

    if not result.get("ok"):
        raise RuntimeError(str(result))

    return result


def setup_webhook():
    result = telegram_api(
        "setWebhook",
        {
            "url": WEBHOOK_URL,
            "secret_token": SECRET,
            "allowed_updates": ["message", "channel_post"]
        }
    )

    logger.info("Webhook successfully configured")


@app.route("/", methods=["GET"])
def home():
    return "Telegram Auto Reaction Bot is LIVE! ❤️"


@app.route("/webhook", methods=["POST"])
def webhook():

    if request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token"
    ) != SECRET:
        return jsonify({"error": "Unauthorized"}), 403

    update = request.get_json(silent=True) or {}

    # START COMMAND
    message = update.get("message")

    if message:
        text = message.get("text", "")
        chat_id = message["chat"]["id"]

        if text.split()[0].split("@")[0].lower() == "/start" if text else False:
            try:
                telegram_api(
                    "sendMessage",
                    {
                        "chat_id": chat_id,
                        "text": (
                            "👋 Hi! Bot Starting...\n\n"
                            "✅ Your Auto Reaction Bot is Active!\n"
                            "🔥 Random emoji reactions enabled.\n\n"
                            "Send /start anytime to check the bot."
                        )
                    }
                )
                logger.info("Start message sent")

            except Exception:
                logger.exception("Start message failed")

    # CHANNEL AUTO REACTION
    post = update.get("channel_post")

    if post:
        emoji = random.choice(EMOJIS)

        try:
            telegram_api(
                "setMessageReaction",
                {
                    "chat_id": post["chat"]["id"],
                    "message_id": post["message_id"],
                    "reaction": [
                        {"type": "emoji", "emoji": emoji}
                    ]
                }
            )

            logger.info("Random reaction added: %s", emoji)

        except Exception:
            logger.exception("Reaction failed")

    return jsonify({"ok": True}), 200


# STARTUP
logger.info("Hi! Bot Starting...")

setup_webhook()

logger.info("Bot is now READY! 🚀")
