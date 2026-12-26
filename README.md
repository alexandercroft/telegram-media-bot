# Personal Telegram bot for downloads and transcripts

**English** · [Русский](README.ru.md)

Send a link to your own Telegram bot and get back the video, or its transcript with a translation. The bot runs on your Mac, with no server to rent. By **Alexander Croft (Александр Крофт)**: this is a cleaned-up version of the bot I use myself.

## What it does

- **Download mode.** A link from YouTube, Instagram, TikTok, Threads or a public Telegram channel comes back as a file in the chat.
- **Transcript mode.** The bot takes the audio, turns speech into text and adds a translation if the recording is in another language.
- **Scribe button** under every file: get the text of what you have just downloaded.
- It answers only its owner.

```text
Telegram ──link──▶ bot.py on your Mac
                     ├─▶ The TET   downloads the video or audio
                     └─▶ SCRIBE    speech → text (Whisper), then translation
Telegram ◀──file or text──┘
```

## What you need

- a Mac with Apple Silicon that stays on while you use the bot
- [Homebrew](https://brew.sh)
- [The TET](https://github.com/alexandercroft/the-tet) and [SCRIBE](https://github.com/alexandercroft/scribe), both free
- about 3 GB for the Whisper model

**The easy way:** open Claude Code or Codex and write: `Set up this bot for me, follow AGENTS.md: https://github.com/alexandercroft/telegram-media-bot`. You will only need to create the bot in Telegram and paste the token into a file.

## Setup

### 1. Create the bot in Telegram

Open [@BotFather](https://t.me/BotFather), send `/newbot`, choose a name and a username. BotFather replies with a **token**.

The token is the password to your bot. Do not post it, do not send it to a chat with an AI, do not commit it to git. If it leaks, send `/revoke` to BotFather.

### 2. Install the two engines

Keep everything in `~/Apps`: macOS may block background programs in Documents, Desktop and Downloads.

```bash
brew install python ffmpeg git
mkdir -p ~/Apps && cd ~/Apps
git clone https://github.com/alexandercroft/the-tet.git
git clone https://github.com/alexandercroft/scribe.git
git clone https://github.com/alexandercroft/telegram-media-bot.git
/opt/homebrew/bin/python3 -m pip install --break-system-packages mlx-whisper
```

Start each engine once to check it. Stop with Ctrl+C.

```bash
~/Apps/the-tet/run.sh     # first run installs its packages; then try a link at http://127.0.0.1:8900
~/Apps/scribe/run.sh      # then try a short file at http://localhost:8930; the first one downloads the model
```

### 3. Install the bot

```bash
cd ~/Apps/telegram-media-bot
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp config.example.json config.json
chmod 600 config.json
```

### 4. Fill in config.json

| Field | What to put there |
|---|---|
| `token` | the token from BotFather |
| `owner_id` | your numeric Telegram ID; leave `null` for now |
| `language` | bot messages: `en` or `ru` |
| `translate_to` | translation language, for example `en` or `ru`; `null` turns translation off |
| `tet_dir` | folder with The TET |
| `scribe_url` | leave as is |

### 5. Find out your ID

Start SCRIBE in one terminal window and the bot in another:

```bash
~/Apps/scribe/run.sh
```

```bash
cd ~/Apps/telegram-media-bot && venv/bin/python bot.py
```

Write anything to your bot. It replies with your Telegram ID. Put that number into `owner_id`, stop the bot with Ctrl+C and start it again. Send a link: the file should arrive.

### 6. Add your email for translation

Translation goes through the free MyMemory service: 5,000 characters a day without an email, 50,000 with one. Put your address into `~/Apps/scribe/config.json`:

```json
{ "mymemory_email": "you@example.com" }
```

Details and alternatives are in the [SCRIBE README](https://github.com/alexandercroft/scribe#translation-add-your-own-email).

### 7. Start automatically

Stop SCRIBE and the bot, then run:

```bash
./autostart.sh
```

From now on macOS starts SCRIBE and the bot at login and restarts them after a crash. A watchdog checks every three minutes that the bot is alive: after sleep it may hang without crashing.

`./autostart.sh --remove` turns it off. `./autostart.sh --print` only shows the service files, in the `build` folder. After you change `config.json`, run `./autostart.sh` again.

## Limits and privacy

- **50 MB.** The Telegram Bot API does not accept larger uploads from a bot. Such files stay in `~/Downloads/telegram-media-bot`, and the bot tells you the path.
- **The Mac must be awake.** When it sleeps, the bot does not answer. Links wait in `queue.json` on disk: after a restart or a lost connection the bot goes on from where it stopped.
- **What leaves your computer.** Files and texts go through Telegram. For translation, the text goes to MyMemory. Speech recognition runs on your Mac.
- **Cookies.** The TET can read cookies from your Chrome for posts that need a login, except on Instagram, where it never uses your account. Sites may restrict an account for automated access, so do not use an account you cannot afford to lose.
- Download only what you have the right to download.

## If something does not work

| What you see | What to do |
|---|---|
| The bot is silent | Is the Mac awake? Look at `~/Library/Logs/com.telegram-media-bot.bot.log` |
| `Conflict: terminated by other getUpdates request` | Two copies are running with one token. Stop one |
| `SCRIBE is not responding` | Start SCRIBE and open http://localhost:8930 |
| `The TET: No such file` | Check `tet_dir` and run `~/Apps/the-tet/run.sh` once |
| A site stopped downloading | `~/Apps/the-tet/venv/bin/pip install -U yt-dlp` |
| `No translation` | The daily limit is over: add your email or wait until tomorrow |

## What was tested

On 24 December 2026, on macOS with Apple Silicon: downloading a YouTube video, transcript, translation, a retry after a failed upload, a file over the limit, a broken link and a stranger writing to the bot. The TET and SCRIBE were real, Telegram was replaced with a stub. The version I use every day runs on the same scheme, but this simplified code has not yet run for weeks on its own. The service files pass Apple's format check; installing them with `autostart.sh` has not been tested. If something breaks, open an issue.

## More tools by the author

- [The TET](https://github.com/alexandercroft/the-tet) — downloads media from YouTube, Instagram, TikTok, Threads and Telegram
- [SCRIBE](https://github.com/alexandercroft/scribe) — turns audio and video into text locally on a Mac
- [WASH](https://github.com/alexandercroft/wash) — removes GPS, metadata and C2PA from photos and videos on your Mac
- [AI video editing](https://github.com/alexandercroft/ai-video-editing) — how to edit video with Claude Code or Codex
- [All tools](https://github.com/alexandercroft)

## Author

**Alexander Croft (Александр Крофт)** — blogger and teacher: Reels, personal brand and AI for content.

[alexandercroft.com](https://alexandercroft.com) · [YouTube](https://www.youtube.com/channel/UCBrvDDFaPYonf-a8apTNDpA) · [Telegram](https://t.me/alexandercroft1) · [Instagram](https://instagram.com/alexandercroft)

## License

[MIT](LICENSE)
