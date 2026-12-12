import asyncio
import random
import aiohttp

# Yahan apne 30 bots ke tokens paste karein
BOT_TOKENS = [
    "TOKEN_1",
    "TOKEN_2",
    "TOKEN_3",
    # ... isi tarah total 30 tokens daalein
]

# Telegram ke valid default reaction emojis
EMOJIS = [
    "👍", "❤️", "🔥", "🥰", "👏", "😁", "🤔", "🤯", "😱", "🎉",
    "🤩", "🙏", "👌", "🕊", "😍", "❤️‍🔥", "💯", "🤣", "⚡", "🏆",
    "🍓", "🍾", "😈", "🤓", "👻", "👀", "😇", "🤝", "🤗", "🫡",
    "🤪", "🗿", "🆒", "💘", "🦄", "😘", "😎", "👾"
]

async def send_reaction(session, token, chat_id, message_id):
    # Chhota random delay taaki reactions natural lagein aur rate-limit na aaye
    await asyncio.sleep(random.uniform(0.1, 1.5))
    
    url = f"https://api.telegram.org/bot{token}/setMessageReaction"
    emoji = random.choice(EMOJIS)
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "reaction": [{"type": "emoji", "emoji": emoji}]
    }
    
    try:
        async with session.post(url, json=payload) as resp:
            data = await resp.json()
            if not data.get("ok"):
                print(f"Error ({token[:10]}...): {data.get('description')}")
    except Exception as e:
        print(f"Request failed ({token[:10]}...): {e}")

async def trigger_all_reactions(session, chat_id, message_id):
    tasks = [
        send_reaction(session, token, chat_id, message_id)
        for token in BOT_TOKENS
    ]
    await asyncio.gather(*tasks)
    print(f"Done: {len(BOT_TOKENS)} reactions sent on message {message_id}")

async def main():
    main_token = BOT_TOKENS[0]
    offset = 0
    print("Auto-Reaction Multi-Bot chalu ho gaya hai...")

    async with aiohttp.ClientSession() as session:
        while True:
            url = f"https://api.telegram.org/bot{main_token}/getUpdates"
            params = {
                "offset": offset,
                "timeout": 30,
                "allowed_updates": ["message", "channel_post"]
            }
            try:
                async with session.get(url, params=params) as resp:
                    data = await resp.json()
                    for update in data.get("result", []):
                        offset = update["update_id"] + 1
                        
                        # Channel post ya Group message dono handle karega
                        post = update.get("channel_post") or update.get("message")
                        if post:
                            chat_id = post["chat"]["id"]
                            msg_id = post["message_id"]
                            asyncio.create_task(trigger_all_reactions(session, chat_id, msg_id))
            except Exception as e:
                print(f"Polling error: {e}")
                await asyncio.sleep(3)

if __name__ == "__main__":
    asyncio.run(main())
    
