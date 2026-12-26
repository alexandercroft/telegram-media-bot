"""Personal Telegram bot: a link in, a video file or a transcript out."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import signal
import time
import uuid
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.error import BadRequest, NetworkError, RetryAfter, TelegramError, TimedOut
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

import engines
from link_queue import LinkQueue

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
HEARTBEAT = Path.home() / "Library" / "Logs" / "telegram-media-bot.heartbeat"
KEEP_DIR = Path.home() / "Downloads" / "telegram-media-bot"  # files Telegram would not take
QUEUE_PATH = ROOT / "queue.json"
JOB_ATTEMPTS = 3    # crashes on one link before the bot reports it and goes on
OFFLINE_PAUSE = 30  # seconds between tries while there is no network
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
        "gave_up": "❌ Did not work after {n} attempts: {url}",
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
        "gave_up": "❌ Не вышло за {n} попытки: {url}",
    },
}

CONFIG: dict = json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.exists() else {}
T = TEXTS[CONFIG.get("language", "en")]

mode = "download"            # one owner, so one mode for the whole bot
links: dict[str, str] = {}   # inline button id -> link
queue = LinkQueue(QUEUE_PATH)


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
    queue.add(update.update_id, message.chat_id, url, mode)  # work() does the rest


async def on_button(update: Update, _context) -> None:
    query = update.callback_query
    if not await is_owner(update):
        return
    url = links.get(query.data)
    if url:
        queue.add(update.update_id, query.message.chat.id, url, "scribe")
    try:
        await query.answer()
    except TelegramError as exc:  # Telegram no longer confirms old taps
        logging.warning("callback answer failed: %s", exc)
    if not url:
        await query.message.reply_text(T["expired"])


async def work(bot) -> None:
    """The only worker: takes links from the queue one by one."""
    while True:
        job = await queue.next()
        gave_up = T["gave_up"].format(n=JOB_ATTEMPTS, url=job["url"])
        try:
            if job["attempts"] >= JOB_ATTEMPTS:
                await finish(bot, job, gave_up)
                queue.remove(job)
                continue
            job["attempts"] += 1
            queue.save()
            await run_job(bot, job)
        except asyncio.CancelledError:
            if job in queue.jobs and job["attempts"]:  # stopped from outside, not the link's fault
                job["attempts"] -= 1
                queue.save()
            raise
        except Exception:
            logging.exception("job failed: %s", job["url"])
            if job in queue.jobs and job["attempts"] >= JOB_ATTEMPTS:
                try:
                    await finish(bot, job, gave_up)
                except TelegramError as exc:
                    logging.warning("cannot report the failed job: %s", exc)
                queue.remove(job)
            else:
                await asyncio.sleep(OFFLINE_PAUSE)


async def run_job(bot, job: dict) -> None:
    if job["status_id"]:
        await edit(bot, job, T["loading"])
    else:
        status = await until_sent(lambda: bot.send_message(job["chat_id"], T["loading"]))
        job["status_id"] = status.message_id
        queue.save()
    folder = None
    try:
        while not folder:
            try:
                folder, files = await asyncio.to_thread(engines.download, CONFIG, job["url"], job["mode"] == "scribe")
            except engines.EngineError:
                if not await wait_online(bot):  # with no network the link is not to blame: try again
                    raise
        done = await (send_transcript if job["mode"] == "scribe" else send_files)(bot, job, files)
        queue.remove(job)
        await edit(bot, job, done)
    except engines.EngineError as exc:
        await finish(bot, job, T["failed"].format(error=exc))
        queue.remove(job)
    finally:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)


async def until_sent(action):
    """Send a text no matter what: with no network, wait. The job stays on disk meanwhile."""
    while True:
        try:
            return await action()
        except RetryAfter as exc:
            wait = exc.retry_after
            await asyncio.sleep((wait.total_seconds() if hasattr(wait, "total_seconds") else wait) + 1)
        except BadRequest:
            raise
        except NetworkError as exc:
            logging.warning("Telegram is unreachable, waiting: %s", exc)
            await asyncio.sleep(OFFLINE_PAUSE)


async def wait_online(bot) -> bool:
    """Wait for Telegram. True if it was unreachable at first."""
    waited = False
    while True:
        try:
            await bot.get_me()
            return waited
        except NetworkError:
            waited = True
            await asyncio.sleep(OFFLINE_PAUSE)


async def edit(bot, job: dict, text: str) -> None:
    """Show progress. A failure here must not stop the job."""
    try:
        await bot.edit_message_text(text, chat_id=job["chat_id"], message_id=job["status_id"])
    except TelegramError as exc:
        logging.warning("status edit failed: %s", exc)


async def finish(bot, job: dict, text: str) -> None:
    """A result that must arrive: edit the status, or send anew if the user deleted it."""
    if job["status_id"]:
        try:
            await until_sent(lambda: bot.edit_message_text(text, chat_id=job["chat_id"], message_id=job["status_id"]))
            return
        except BadRequest:
            pass
    await until_sent(lambda: bot.send_message(job["chat_id"], text))


async def send_files(bot, job: dict, files: list[Path]) -> str:
    chat = job["chat_id"]
    key = uuid.uuid4().hex
    links[key] = job["url"]
    button = InlineKeyboardMarkup([[InlineKeyboardButton("📝 Scribe", callback_data=key)]])
    for index, path in enumerate(files):
        if path.name in job["sent"] or path.name in job["kept"]:
            continue  # delivered before a restart
        markup = button if index == len(files) - 1 else None
        fits = path.stat().st_size <= engines.MAX_FILE_BYTES
        if fits and (await send(lambda: upload(bot, chat, path, markup))
                     or await wait_online(bot) and await send(lambda: upload(bot, chat, path, markup))):
            job["sent"].append(path.name)
        else:
            kept = keep(path)
            text = T["kept"].format(name=kept.name, path=kept)
            await until_sent(lambda: bot.send_message(chat, text, reply_markup=markup))
            job["kept"].append(path.name)
        queue.save()
    return T["sent"].format(sent=len(job["sent"]), total=len(files))


async def upload(bot, chat: int, path: Path, markup) -> None:
    with path.open("rb") as media:  # reopened on every attempt
        if path.suffix.lower() in VIDEO_EXTS:
            await bot.send_video(chat, video=media, filename=path.name, supports_streaming=True, reply_markup=markup)
        else:
            await bot.send_document(chat, document=media, filename=path.name, reply_markup=markup)


async def send_transcript(bot, job: dict, files: list[Path]) -> str:
    await edit(bot, job, T["hearing"])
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
        await until_sent(lambda: bot.send_message(job["chat_id"], part))
    return T["done"]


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


async def start_tasks(app: Application) -> None:
    """The worker, and the heartbeat: watchdog.sh restarts the bot when the mark gets old."""
    async def beat() -> None:
        while True:
            if app.updater and app.updater.running:
                HEARTBEAT.write_text(str(int(time.time())))
            await asyncio.sleep(60)
    app.bot_data["heartbeat"] = asyncio.create_task(beat())
    worker = app.bot_data["worker"] = asyncio.create_task(work(app.bot))

    # The watchdog stops the bot with SIGTERM. Cancel the worker at once, before the slow
    # shutdown: launchd kills the process soon, and the attempt would count against the link.
    def stop() -> None:
        worker.cancel()
        raise SystemExit
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stop)


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    if not CONFIG.get("token"):
        raise SystemExit("Copy config.example.json to config.json and put the token from @BotFather there")
    app = (
        Application.builder().token(CONFIG["token"])
        .connect_timeout(30).read_timeout(60).write_timeout(120).media_write_timeout(300)
        .post_init(start_tasks).build()
    )
    app.add_handler(CommandHandler("start", on_start))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.UpdateType.MESSAGE, on_text, block=False))
    app.run_polling()


if __name__ == "__main__":
    main()
