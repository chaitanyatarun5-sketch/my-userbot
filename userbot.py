import asyncio
import json
import os
import re
from aiohttp import web
from telethon import TelegramClient, events
from telethon.errors import FloodWaitError
from telethon.sessions import StringSession

# ==================== CONFIG ====================
API_ID = int(os.getenv("API_ID", "39105091"))
API_HASH = os.getenv("API_HASH", "257594e70a9926b6bb44644e17be94a9")
BOT_TOKEN = os.getenv("BOT_TOKEN", "9012704536:AAHyyz_gtSreAL0v_g70Xl2NdhYKRlgjP70")
HOSTER_ID = int(os.getenv("HOSTER_ID", "8748308845"))
PORT = int(os.getenv("PORT", "8080"))

BOT_BRAND = "RelayX Prime"
RELAY_MAP_FILE = "relay_map.json"


# ==================== STORAGE ====================
def load_relay_map() -> dict:
    if os.path.exists(RELAY_MAP_FILE):
        try:
            with open(RELAY_MAP_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return {str(k): v for k, v in data.items()}
        except Exception as e:
            print(f"[RelayMap Load Error] {e}", flush=True)
    return {}


def save_relay_map(mapping: dict) -> None:
    try:
        with open(RELAY_MAP_FILE, "w", encoding="utf-8") as f:
            json.dump(mapping, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[RelayMap Save Error] {e}", flush=True)


relay_map = load_relay_map()
known_users = set()

for _val in relay_map.values():
    try:
        known_users.add(int(_val))
    except Exception:
        pass


# ==================== CLIENT ====================
bot = TelegramClient(
    StringSession(),
    API_ID,
    API_HASH,
    connection_retries=None,
    retry_delay=2,
    auto_reconnect=True,
)


async def resolve_target(target_str: str):
    raw = target_str.strip().lstrip("@")
    if raw.isdigit():
        return int(raw)
    try:
        entity = await bot.get_entity(raw)
        return getattr(entity, "id", raw)
    except Exception:
        return raw


def extract_user_id_from_text(text: str):
    if not text:
        return None
    match = re.search(r"\b(?:ID|User ID):\s*`?(\d+)`?", text)
    if match:
        return int(match.group(1))
    return None


# ==================== RELAY HANDLERS ====================
@bot.on(events.NewMessage(pattern=r"^/start(?:\s+.*)?$", func=lambda e: e.is_private))
async def start_cmd(event):
    sender_id = event.sender_id
    if not sender_id:
        return

    known_users.add(int(sender_id))

    if int(sender_id) == int(HOSTER_ID):
        await event.reply(
            f"⚡ **{BOT_BRAND} — Hoster Control**\n\n"
            "• **Reply to a user:** Relayed message par **Reply** karke likho.\n"
            "• **DM someone:** `/dm <user_id_or_username> <message>`\n"
            "• **Active users:** `/users`\n"
            "• **Status:** `/status`"
        )
        return

    sender = await event.get_sender()
    fname = (getattr(sender, "first_name", None) or "User").strip()
    uname = f"@{sender.username}" if getattr(sender, "username", None) else "No Username"

    header = (
        f"📩 **{BOT_BRAND} — New User Started**\n"
        f"• **From:** [{fname}](tg://user?id={sender_id}) ({uname})\n"
        f"• **User ID:** `{sender_id}`\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"/start"
    )
    try:
        sent = await bot.send_message(HOSTER_ID, header)
        relay_map[str(sent.id)] = int(sender_id)
        save_relay_map(relay_map)
    except Exception as e:
        print(f"[Start Relay Error] {e}", flush=True)

    await event.reply(
        f"👋 **Namaste {fname}!**\n"
        "Aapka message hoster tak pahuncha diya gaya hai. Jab reply aayega toh yahin mil jayega."
    )


@bot.on(events.NewMessage(pattern=r"^/status$", func=lambda e: e.is_private and int(e.sender_id) == int(HOSTER_ID)))
async def status_cmd(event):
    await event.reply(
        f"✅ **{BOT_BRAND} Online**\n"
        f"• **Hoster ID:** `{HOSTER_ID}`\n"
        f"• **Tracked Threads:** `{len(relay_map)}`\n"
        f"• **Known Users:** `{len(known_users)}`"
    )


@bot.on(events.NewMessage(pattern=r"^/users$", func=lambda e: e.is_private and int(e.sender_id) == int(HOSTER_ID)))
async def users_cmd(event):
    if not known_users:
        await event.reply("ℹ️ Abhi tak kisi user ne bot ke saath interact nahi kiya hai.")
        return
    ids = sorted(known_users)[-30:]
    lines = [f"👥 **Known DM Users ({len(known_users)} total, showing last {len(ids)}):**"]
    for uid in ids:
        lines.append(f"• `{uid}`")
    await event.reply("\n".join(lines))


@bot.on(events.NewMessage(pattern=r"^/dm\s+(\S+)\s+([\s\S]+)$", func=lambda e: e.is_private and int(e.sender_id) == int(HOSTER_ID)))
async def hoster_dm_cmd(event):
    target_raw = event.pattern_match.group(1).strip()
    msg_text = event.pattern_match.group(2).strip()
    peer = await resolve_target(target_raw)

    try:
        if event.media:
            sent_msg = await bot.send_file(peer, event.media, caption=msg_text)
        else:
            sent_msg = await bot.send_message(peer, msg_text)

        peer_obj = getattr(sent_msg, "peer_id", None)
        resolved_id = getattr(peer_obj, "user_id", peer if isinstance(peer, int) else None)
        if resolved_id:
            known_users.add(int(resolved_id))

        confirm = await event.reply(
            f"✅ **DM sent via {BOT_BRAND} to `{target_raw}`**\n"
            "*(Is message par reply karoge toh unhe wapas chala jayega.)*"
        )
        if resolved_id:
            relay_map[str(confirm.id)] = int(resolved_id)
            relay_map[str(sent_msg.id)] = int(resolved_id)
            save_relay_map(relay_map)
    except FloodWaitError as f:
        await asyncio.sleep(f.seconds + 0.5)
        await event.reply(f"⏳ FloodWait: `{f.seconds}`s baad try karo.")
    except Exception as e:
        await event.reply(
            f"❌ **DM send fail (`{target_raw}`):** `{e}`\n"
            "*Note: Bot unhi users ko pehla message bhej sakta hai jo pehle bot ko `/start` ya message kar chuke hain.*"
        )


@bot.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
async def relay_incoming_handler(event):
    sender_id = event.sender_id
    if not sender_id:
        return

    raw_text = (event.raw_text or "").strip()
    if raw_text.startswith("/start"):
        return

    # 1. Hoster bot ke kisi relayed message par REPLY kar raha hai
    if int(sender_id) == int(HOSTER_ID) and event.is_reply:
        if raw_text.startswith("/"):
            return
        rep = await event.get_reply_message()
        target_id = relay_map.get(str(rep.id)) if rep else None
        if not target_id and rep:
            target_id = extract_user_id_from_text(rep.raw_text or "")

        if not target_id:
            await event.reply("⚠️ Is message se target user ID nahi mili. `/dm <user_id> <msg>` use karo.")
            return

        try:
            target_int = int(target_id)
            known_users.add(target_int)
            if event.media:
                await bot.send_file(target_int, event.media, caption=raw_text or "")
            else:
                await bot.send_message(target_int, raw_text or "")
            await event.reply(f"✅ **Reply sent to `{target_int}`**")
        except FloodWaitError as f:
            await asyncio.sleep(f.seconds + 0.5)
            await event.reply(f"⏳ FloodWait: `{f.seconds}`s baad try karo.")
        except Exception as e:
            await event.reply(f"❌ **Reply fail (`{target_id}`):** `{e}`")
        return

    # 2. Hoster normal message bhej raha hai (without reply)
    if int(sender_id) == int(HOSTER_ID):
        if raw_text.startswith("/"):
            return
        await event.reply(
            "ℹ️ **Kisi user ko reply karne ke liye uske relayed message par REPLY karo.**\n"
            "• Naya DM bhejne ke liye: `/dm <user_id_or_username> <message>`"
        )
        return

    # 3. Normal user ne bot ko DM kiya -> Hoster ke paas relay karo
    known_users.add(int(sender_id))
    sender = await event.get_sender()
    fname = (getattr(sender, "first_name", None) or "User").strip()
    uname = f"@{sender.username}" if getattr(sender, "username", None) else "No Username"

    relay_text = (
        f"📩 **{BOT_BRAND} — DM Relay**\n"
        f"• **From:** [{fname}](tg://user?id={sender_id}) ({uname})\n"
        f"• **User ID:** `{sender_id}`\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"{raw_text or '[Media]'}"
    )

    try:
        if event.media:
            sent = await bot.send_file(HOSTER_ID, event.media, caption=relay_text[:1024])
        else:
            sent = await bot.send_message(HOSTER_ID, relay_text[:4000])
        relay_map[str(sent.id)] = int(sender_id)
        save_relay_map(relay_map)
    except Exception as e:
        print(f"[Relay Forward Error] from={sender_id}: {e}", flush=True)


# ==================== WEB SERVER (RENDER KEEP-ALIVE) ====================
async def health_handler(request):
    return web.Response(text=f"{BOT_BRAND} is running")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    print(f"[Web] Keep-alive server listening on port {PORT}", flush=True)


async def main():
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        raise RuntimeError("BOT_TOKEN set nahi hai! Apna BotFather token daalo.")
    await start_web_server()
    await bot.start(bot_token=BOT_TOKEN)
    print(f"{BOT_BRAND} started successfully.", flush=True)
    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
