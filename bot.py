"""Personal Telegram bot: a link in, a video file or a transcript out."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import time
import uuid
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.error import NetworkError, RetryAfter, TimedOut
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

import engines

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
HEARTBEAT = Path.home() / "Library" / "Logs" / "telegram-media-bot.heartbeat"
KEEP_DIR = Path.home() / "Downloads" / "telegram-media-bot"  # files Telegram would not take
MAX_FILE_BYTES = 50 * 1024 * 1024  # Bot API upload limit
MAX_TEXT_CHARS = 3500
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
URL_RE = re.compile(r"https?://\S+")

TEXTS = {
    "en": {
        "download": "📥 Mode: download", "scribe": "📝 Mode: transcript",
        "hello": "Send me a link. The button below switches the mode: file or transcript.",
        "no_owner": "Your Telegram ID: {id}\nPut it into config.json as owner_id and restart the bot.",
        "denied": "⛔ This is a private bot.",
        "loading": "⏳ Downloading…", "hearing": "⏳ Transcribing…", "done": "✅ Done.",
        "sent": "✅ Sent {sent} of {total}.", "failed": "❌ {error}",
        "kept": "📁 Could not send {name}: over 50 MB or a network error. Saved here: {path}",
        "translation": "Translation:", "no_translation": "⚠️ No translation: {error}",
        "empty": "(no speech found)", "expired": "Send the link again, please.",
    },
    "ru": {
        "download": "📥 Режим: скачать", "scribe": "📝 Режим: расшифровка",
        "hello": "Пришли ссылку. Кнопка внизу переключает режим: файл или текст.",
        "no_owner": "Твой Telegram ID: {id}\nВпиши его в config.json как owner_id и перезапусти бота.",
        "denied": "⛔ Это личный бот.",
        "loading": "⏳ Качаю…", "hearing": "⏳ Расшифровываю…", "done": "✅ Готово.",
        "sent": "✅ Отправил {sent} из {total}.", "failed": "❌ {error}",
        "kept": "📁 Не смог отправить {name}: больше 50 МБ или сбой сети. Лежит здесь: {path}",
        "translation": "Перевод:", "no_translation": "⚠️ Без перевода: {error}",
        "empty": "(речи нет)", "expired": "Пришли ссылку ещё раз.",
    },
}

CONFIG: dict = json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.exists() else {}
T = TEXTS[CONFIG.get("language", "en")]

mode = "download"            # one owner, so one mode for the whole bot
links: dict[str, str] = {}   # inline button id -> link


def keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup([[T[mode]]], resize_keyboard=True, is_persistent=True)


async def is_owner(update: Update) -> bool:
    user = update.effective_user
    owner = CONFIG.get("owner_id")
    if owner and user and user.id == int(owner):
        return True
    if user and update.effective_message:
        text = T["denied"] if owner else T["no_owner"].format(id=user.id)
        await update.effective_message.reply_text(text)
    return False


async def send(action, attempts: int = 4) -> bool:
    """Run a send with retries. `action` must return a new coroutine on every call."""
    for attempt in range(1, attempts + 1):
        try:
            await action()
            return True
        except RetryAfter as exc:
            wait = exc.retry_after
            await asyncio.sleep((wait.total_seconds() if hasattr(wait, "total_seconds") else wait) + 1)
        except (TimedOut, NetworkError) as exc:
            logging.warning("send failed, attempt %d: %s", attempt, exc)
            if attempt < attempts:
                await asyncio.sleep(3 * attempt)
    return False


async def on_start(update: Update, _context) -> None:
    if await is_owner(update):
        await update.effective_message.reply_text(T["hello"], reply_markup=keyboard())


async def on_text(update: Update, _context) -> None:
    global mode
    if not await is_owner(update):
        return
    message = update.effective_message
    if message.text in (T["download"], T["scribe"]):
        mode = "scribe" if mode == "download" else "download"
        await message.reply_text(T[mode], reply_markup=keyboard())
        return
    match = URL_RE.search(message.text)
    if not match:
        await message.reply_text(T["hello"], reply_markup=keyboard())
        return
    url = match.group(0).rstrip(").,;")
    await (send_transcript if mode == "scribe" else send_files)(message, url)


async def on_button(update: Update, _context) -> None:
    query = update.callback_query
    await query.answer()
    if not await is_owner(update):
        return
    url = links.get(query.data)
    if url:
        await send_transcript(query.message, url)
    else:
        await query.message.reply_text(T["expired"])


async def send_files(message, url: str) -> None:
    status = await message.reply_text(T["loading"])
    try:
        folder, files = await asyncio.to_thread(engines.download, CONFIG, url)
    except engines.EngineError as exc:
        await status.edit_text(T["failed"].format(error=exc))
        return
    try:
        key = uuid.uuid4().hex
        links[key] = url
        button = InlineKeyboardMarkup([[InlineKeyboardButton("📝 Scribe", callback_data=key)]])
        sent = 0
        for index, path in enumerate(files):
            markup = button if index == len(files) - 1 else None
            if path.stat().st_size <= MAX_FILE_BYTES and await send(lambda: upload(message, path, markup)):
                sent += 1
                continue
            kept = keep(path)
            await send(lambda: message.reply_text(T["kept"].format(name=kept.name, path=kept), reply_markup=markup))
        await status.edit_text(T["sent"].format(sent=sent, total=len(files)))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


async def upload(message, path: Path, markup) -> None:
    with path.open("rb") as media:  # reopened on every attempt
        if path.suffix.lower() in VIDEO_EXTS:
            await message.reply_video(video=media, filename=path.name, supports_streaming=True, reply_markup=markup)
        else:
            await message.reply_document(document=media, filename=path.name, reply_markup=markup)


async def send_transcript(message, url: str) -> None:
    status = await message.reply_text(T["loading"])
    folder = None
    try:
        folder, files = await asyncio.to_thread(engines.download, CONFIG, url, True)
        await status.edit_text(T["hearing"])
        file_id, text, language = await asyncio.to_thread(engines.transcribe, CONFIG, files[0])
        text = text.strip() or T["empty"]
        target = CONFIG.get("translate_to")
        if target and language != target and text != T["empty"]:
            try:
                translation = await asyncio.to_thread(engines.translate, CONFIG, file_id, target)
                text += f"\n\n———\n{T['translation']}\n\n{translation}"
            except engines.EngineError as exc:  # the transcript is still useful without it
                text += "\n\n" + T["no_translation"].format(error=exc)
        for part in split_text(text):
            await send(lambda: message.reply_text(part))
        await status.edit_text(T["done"])
    except engines.EngineError as exc:
        await status.edit_text(T["failed"].format(error=exc))
    finally:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)


def split_text(text: str, limit: int = MAX_TEXT_CHARS) -> list[str]:
    parts = []
    while len(text) > limit:
        cut = max(text.rfind("\n", 0, limit), text.rfind(" ", 0, limit))
        cut = cut if cut > 0 else limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    return parts + [text] if text else parts


def keep(path: Path) -> Path:
    KEEP_DIR.mkdir(parents=True, exist_ok=True)
    target = KEEP_DIR / path.name
    if target.exists():
        target = target.with_name(f"{path.stem}-{uuid.uuid4().hex[:8]}{path.suffix}")
    return Path(shutil.move(path, target))


async def start_heartbeat(app: Application) -> None:
    """Write the time once a minute: watchdog.sh restarts the bot when the mark gets old."""
    async def beat() -> None:
        while True:
            if app.updater and app.updater.running:
                HEARTBEAT.write_text(str(int(time.time())))
            await asyncio.sleep(60)
    app.bot_data["heartbeat"] = asyncio.create_task(beat())


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    if not CONFIG.get("token"):
        raise SystemExit("Copy config.example.json to config.json and put the token from @BotFather there")
    app = (
        Application.builder().token(CONFIG["token"])
        .connect_timeout(30).read_timeout(60).write_timeout(120).media_write_timeout(300)
        .post_init(start_heartbeat).build()
    )
    app.add_handler(CommandHandler("start", on_start))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.UpdateType.MESSAGE, on_text))
    app.run_polling()


if __name__ == "__main__":
    main()
