import os
import io
import time
import base64
import logging
import threading
from collections import defaultdict, deque
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
SECRET = os.environ.get("WEBHOOK_SECRET", "").strip()
BASE_URL = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
WEBHOOK_URL = f"{BASE_URL}/webhook" if BASE_URL else ""

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

ENV_TEXT_MODEL = os.environ.get("GEMINI_MODEL", "").strip()
ENV_IMAGE_MODEL = os.environ.get("IMAGE_MODEL", "").strip()
ENV_VIDEO_MODEL = os.environ.get("VIDEO_MODEL", "").strip()

TEXT_MODELS = ([ENV_TEXT_MODEL] if ENV_TEXT_MODEL else []) + [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-flash"
]

IMAGE_MODELS = ([ENV_IMAGE_MODEL] if ENV_IMAGE_MODEL else []) + [
    "gemini-3.5-flash-image",
    "gemini-2.5-flash-image",
    "imagen-4.0-generate-001",
    "imagen-3.0-generate-002"
]

VIDEO_MODELS = ([ENV_VIDEO_MODEL] if ENV_VIDEO_MODEL else []) + [
    "veo-3.0-generate-001",
    "veo-3.0-fast-generate-001",
    "veo-2.0-generate-001"
]

SYSTEM_PROMPT = os.environ.get(
    "SYSTEM_PROMPT",
    "You are a helpful, smart, and concise AI assistant on Telegram."
).strip()

chat_histories = defaultdict(lambda: deque(maxlen=12))
history_lock = threading.Lock()
BOT_USERNAME = ""


def telegram_request(method, payload=None, files=None):
    if not BOT_TOKEN:
        return {}
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    try:
        if files:
            r = requests.post(url, data=payload, files=files, timeout=60)
        else:
            r = requests.post(url, json=payload, timeout=20)
        return r.json()
    except Exception:
        logging.exception("Telegram API error on %s", method)
        return {}


def google_ai_post(model, action, body, timeout=45):
    endpoints = [
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:{action}?key={GEMINI_API_KEY}",
        f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model}:{action}?key={GEMINI_API_KEY}"
    ]
    if GEMINI_API_KEY.startswith("AQ."):
        endpoints.reverse()

    last_status = 500
    last_data = {}
    for url in endpoints:
        r = requests.post(url, json=body, timeout=timeout)
        last_status = r.status_code
        try:
            last_data = r.json()
        except Exception:
            last_data = {"error": {"message": r.text[:200]}}

        if r.status_code == 200:
            return 200, last_data

        err_msg = last_data.get("error", {}).get("message", "").lower()
        if "api key not valid" not in err_msg and r.status_code not in (400, 403, 404):
            break

    return last_status, last_data


def is_model_unavailable(status, data):
    err_msg = data.get("error", {}).get("message", "").lower()
    return status == 404 or any(
        phrase in err_msg
        for phrase in ("no longer available", "not found", "not supported for")
    )


def send_safe_message(chat_id, text, reply_to_message_id=None):
    chunks = [text[i:i + 4000] for i in range(0, len(text), 4000)] or ["(Empty response)"]
    for idx, chunk in enumerate(chunks):
        payload = {
            "chat_id": chat_id,
            "text": chunk,
            "parse_mode": "Markdown"
        }
        if idx == 0 and reply_to_message_id:
            payload["reply_to_message_id"] = reply_to_message_id

        res = telegram_request("sendMessage", payload)
        if not res.get("ok"):
            payload.pop("parse_mode", None)
            telegram_request("sendMessage", payload)


def ask_gemini(chat_id, user_text):
    if not GEMINI_API_KEY:
        return "⚠️ `GEMINI_API_KEY` Render Environment mein missing hai."

    with history_lock:
        messages = list(chat_histories[chat_id])
    messages.append({"role": "user", "parts": [{"text": user_text}]})

    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": messages
    }

    try:
        status, data = 500, {}
        for model in TEXT_MODELS:
            status, data = google_ai_post(model, "generateContent", body, timeout=30)
            if status == 200 or not is_model_unavailable(status, data):
                break

        if status != 200:
            err = data.get("error", {}).get("message", "Unknown API error")
            return f"⚠️ AI Error: {err}"

        candidates = data.get("candidates", [])
        if not candidates:
            return "⚠️ Koi response generate nahi hua. Prompt thoda badal kar try karein."

        parts = candidates[0].get("content", {}).get("parts", [])
        reply_text = "".join(p.get("text", "") for p in parts).strip()
        if not reply_text:
            return "⚠️ Empty response mila."

        with history_lock:
            chat_histories[chat_id].append({"role": "user", "parts": [{"text": user_text}]})
            chat_histories[chat_id].append({"role": "model", "parts": [{"text": reply_text}]})

        return reply_text
    except Exception:
        logging.exception("Text generation failed")
        return "⚠️ AI se connect karte waqt error aaya."


def generate_and_send_image(chat_id, prompt, reply_to_id=None):
    if not GEMINI_API_KEY:
        send_safe_message(chat_id, "⚠️ `GEMINI_API_KEY` missing hai.", reply_to_id)
        return

    telegram_request("sendChatAction", {"chat_id": chat_id, "action": "upload_photo"})

    try:
        status, data = 500, {}
        used_model = IMAGE_MODELS[0]

        for model in IMAGE_MODELS:
            used_model = model
            if model.startswith("imagen"):
                body = {
                    "instances": [{"prompt": prompt}],
                    "parameters": {"sampleCount": 1}
                }
                status, data = google_ai_post(model, "predict", body, timeout=45)
            else:
                body = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseModalities": ["IMAGE"]}
                }
                status, data = google_ai_post(model, "generateContent", body, timeout=45)

            if status == 200 or not is_model_unavailable(status, data):
                break

        if status != 200:
            err = data.get("error", {}).get("message", "Image generation failed")
            send_safe_message(chat_id, f"⚠️ Image Error: {err}", reply_to_id)
            return

        img_bytes = None
        mime_type = "image/png"

        if used_model.startswith("imagen"):
            preds = data.get("predictions", [])
            if preds and preds[0].get("bytesBase64Encoded"):
                img_bytes = base64.b64decode(preds[0]["bytesBase64Encoded"])
                mime_type = preds[0].get("mimeType", "image/png")
        else:
            for cand in data.get("candidates", []):
                for part in cand.get("content", {}).get("parts", []):
                    inline = part.get("inlineData") or part.get("inline_data")
                    if inline and inline.get("data"):
                        img_bytes = base64.b64decode(inline["data"])
                        mime_type = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                        break
                if img_bytes:
                    break

        if not img_bytes:
            send_safe_message(chat_id, "⚠️ Model ne image return nahi ki. Prompt change karke try karein.", reply_to_id)
            return

        ext = "jpg" if "jpeg" in mime_type or "jpg" in mime_type else "png"
        payload = {"chat_id": chat_id, "caption": f"🖼️ {prompt[:900]}"}
        if reply_to_id:
            payload["reply_to_message_id"] = reply_to_id

        telegram_request(
            "sendPhoto",
            payload=payload,
            files={"photo": (f"image.{ext}", io.BytesIO(img_bytes), mime_type)}
        )
    except Exception:
        logging.exception("Image generation error")
        send_safe_message(chat_id, "⚠️ Image banate waqt server error aaya.", reply_to_id)


def generate_and_send_video(chat_id, prompt, reply_to_id=None):
    if not GEMINI_API_KEY:
        send_safe_message(chat_id, "⚠️ `GEMINI_API_KEY` missing hai.", reply_to_id)
        return

    status_msg = telegram_request("sendMessage", {
        "chat_id": chat_id,
        "text": "🎬 8-second AI video generate ho rahi hai... (30–90 sec lag sakte hain)",
        **({"reply_to_message_id": reply_to_id} if reply_to_id else {})
    })
    status_msg_id = status_msg.get("result", {}).get("message_id")

    body = {
        "instances": [{"prompt": prompt}],
        "parameters": {
            "aspectRatio": "16:9",
            "durationSeconds": 8
        }
    }

    try:
        status, op_data = 500, {}
        for model in VIDEO_MODELS:
            status, op_data = google_ai_post(model, "predictLongRunning", body, timeout=30)
            if status == 200 or not is_model_unavailable(status, op_data):
                break

        if status != 200:
            err = op_data.get("error", {}).get("message", "Video start failed")
            send_safe_message(chat_id, f"⚠️ Video Error: {err}", reply_to_id)
            return

        op_name = op_data.get("name")
        if not op_name:
            send_safe_message(chat_id, "⚠️ Video operation start nahi ho paya.", reply_to_id)
            return

        if op_name.startswith("projects/"):
            poll_url = f"https://aiplatform.googleapis.com/v1/{op_name}?key={GEMINI_API_KEY}"
        else:
            poll_url = f"https://generativelanguage.googleapis.com/v1beta/{op_name}?key={GEMINI_API_KEY}"

        result_data = None
        for _ in range(24):
            time.sleep(8)
            telegram_request("sendChatAction", {"chat_id": chat_id, "action": "upload_video"})
            poll_res = requests.get(poll_url, timeout=20).json()
            if poll_res.get("done"):
                result_data = poll_res
                break

        if not result_data:
            send_safe_message(chat_id, "⚠️ Video generation timeout ho gayi. Dobara try karein.", reply_to_id)
            return

        if result_data.get("error"):
            err = result_data["error"].get("message", "Video generation error")
            send_safe_message(chat_id, f"⚠️ Video Error: {err}", reply_to_id)
            return

        resp_obj = result_data.get("response", {})
        samples = (
            resp_obj.get("generateVideoResponse", {}).get("generatedSamples")
            or resp_obj.get("videos")
            or []
        )
        if not samples:
            send_safe_message(chat_id, "⚠️ Video file output mein nahi mili (safety filter ya quota issue).", reply_to_id)
            return

        sample = samples[0]
        video_uri = sample.get("video", {}).get("uri") or sample.get("uri")
        video_b64 = sample.get("video", {}).get("bytesBase64Encoded") or sample.get("bytesBase64Encoded")

        if video_b64:
            video_bytes = base64.b64decode(video_b64)
        elif video_uri:
            vid_resp = requests.get(
                video_uri,
                headers={"x-goog-api-key": GEMINI_API_KEY},
                allow_redirects=True,
                timeout=60
            )
            if vid_resp.status_code != 200:
                sep = "&" if "?" in video_uri else "?"
                vid_resp = requests.get(
                    f"{video_uri}{sep}key={GEMINI_API_KEY}",
                    allow_redirects=True,
                    timeout=60
                )
            if vid_resp.status_code != 200:
                send_safe_message(chat_id, "⚠️ Generated video download nahi ho payi.", reply_to_id)
                return
            video_bytes = vid_resp.content
        else:
            send_safe_message(chat_id, "⚠️ Video output format unsupported hai.", reply_to_id)
            return

        payload = {"chat_id": chat_id, "caption": f"🎬 8s Video: {prompt[:900]}"}
        if reply_to_id:
            payload["reply_to_message_id"] = reply_to_id

        telegram_request(
            "sendVideo",
            payload=payload,
            files={"video": ("ai_video_8s.mp4", io.BytesIO(video_bytes), "video/mp4")}
        )

        if status_msg_id:
            telegram_request("deleteMessage", {"chat_id": chat_id, "message_id": status_msg_id})

    except Exception:
        logging.exception("Video generation error")
        send_safe_message(chat_id, "⚠️ Video banate waqt server error aaya.", reply_to_id)


def strip_bot_mention(text):
    if BOT_USERNAME:
        text = text.replace(f"@{BOT_USERNAME}", "").replace(f"@{BOT_USERNAME.lower()}", "")
    return text.strip()


def process_message(msg):
    chat_id = msg["chat"]["id"]
    chat_type = msg["chat"].get("type", "private")
    message_id = msg["message_id"]
    text = msg.get("text", "").strip()
    reply_id = message_id if chat_type != "private" else None

    if not text:
        return

    if text.startswith("/start"):
        send_safe_message(
            chat_id,
            "🤖 *All-in-One AI Bot Active!*\n\n"
            "• *AI Chat:* DM mein koi bhi message bhejein (groups mein `/ask <sawal>`)\n"
            "• *AI Image:* `/img <prompt>` (e.g. `/img neon gaming logo`)\n"
            "• *8s AI Video:* `/vid <prompt>` (e.g. `/vid cinematic bike ride at night`)\n"
            "• *Reset Memory:* `/clear`"
        )
        return

    if text.startswith("/clear"):
        with history_lock:
            chat_histories[chat_id].clear()
        send_safe_message(chat_id, "🧹 Chat memory clear ho gayi!")
        return

    if text.startswith("/img") or text.startswith("/image"):
        cmd = "/image" if text.startswith("/image") else "/img"
        prompt = strip_bot_mention(text.replace(cmd, "", 1))
        if not prompt:
            send_safe_message(chat_id, "Usage: `/img futuristic sports car in neon city`", reply_id)
            return
        generate_and_send_image(chat_id, prompt, reply_id)
        return

    if text.startswith("/vid") or text.startswith("/video"):
        cmd = "/video" if text.startswith("/video") else "/vid"
        prompt = strip_bot_mention(text.replace(cmd, "", 1))
        if not prompt:
            send_safe_message(chat_id, "Usage: `/vid drone shot of mountains at sunset`", reply_id)
            return
        generate_and_send_video(chat_id, prompt, reply_id)
        return

    if chat_type in ("group", "supergroup"):
        is_ask_cmd = text.startswith("/ask")
        is_mentioned = BOT_USERNAME and f"@{BOT_USERNAME.lower()}" in text.lower()
        replied_user = msg.get("reply_to_message", {}).get("from", {}).get("username", "")
        is_reply_to_bot = BOT_USERNAME and replied_user.lower() == BOT_USERNAME.lower()

        if not (is_ask_cmd or is_mentioned or is_reply_to_bot):
            return

        if is_ask_cmd:
            text = text.replace("/ask", "", 1)
        text = strip_bot_mention(text)
        if not text:
            send_safe_message(chat_id, "Usage: `/ask Python kya hai?`", reply_id)
            return

    telegram_request("sendChatAction", {"chat_id": chat_id, "action": "typing"})
    reply = ask_gemini(chat_id, text)
    send_safe_message(chat_id, reply, reply_id)


def setup_bot():
    global BOT_USERNAME
    if not BOT_TOKEN:
        logging.error("BOT_TOKEN missing!")
        return

    me = telegram_request("getMe", {})
    if me.get("ok"):
        BOT_USERNAME = me["result"].get("username", "")
        logging.info("Connected as @%s", BOT_USERNAME)

    if WEBHOOK_URL:
        payload = {"url": WEBHOOK_URL, "allowed_updates": ["message"]}
        if SECRET:
            payload["secret_token"] = SECRET
        res = telegram_request("setWebhook", payload)
        logging.info("Webhook setup: %s", res)


@app.route("/")
def home():
    return f"AI Text + Image + 8s Video Bot Running! (@{BOT_USERNAME})"


@app.route("/webhook", methods=["POST"])
def webhook():
    if SECRET and request.headers.get("X-Telegram-Bot-Api-Secret-Token") != SECRET:
        return jsonify({"ok": False}), 403

    update = request.json or {}
    msg = update.get("message")

    if msg and msg.get("text"):
        threading.Thread(target=process_message, args=(msg,), daemon=True).start()

    return jsonify({"ok": True})


setup_bot()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
    
