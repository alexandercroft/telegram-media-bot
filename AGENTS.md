# AGENTS.md — setting up the bot for a user

Instructions for an AI coding agent. Reply in the user's language. Full guide: [README.md](README.md), Russian: [README.ru.md](README.ru.md).

## Hard rules

1. Never ask for the token in chat, never print it, never read `config.json` back into the conversation. The user pastes the token into the file.
2. Do not create accounts and do not talk to BotFather for the user.
3. Before installing anything, say what will be installed and how much space it takes, and wait for "yes".
4. Do not run `autostart.sh` until a manual run has worked.

## Order of work

1. Check: macOS, Apple Silicon (`uname -m` is `arm64`), Homebrew, `python3`, `ffmpeg`, free disk space (about 5 GB).
2. Clone `the-tet`, `scribe` and this repository into `~/Apps`. If a folder exists, look at it first and do not overwrite it.
3. Install SCRIBE's `mlx-whisper`, run `~/Apps/scribe/run.sh --check`.
4. Run `~/Apps/the-tet/run.sh` once so that it creates its `venv`. Check: `~/Apps/the-tet/venv/bin/python ~/Apps/the-tet/cli.py URL -o FOLDER`.
5. Create the bot's `venv`, copy `config.example.json` to `config.json`, `chmod 600 config.json`. Set `language` and `translate_to` to the user's language.
6. Ask the user to create a bot in @BotFather and to paste the token into `config.json`.
7. Start SCRIBE and the bot. Ask the user to write to the bot, put the ID it replies with into `owner_id`, restart.
8. Ask the user to send a link in both modes. Only then offer `autostart.sh`. Links wait in `queue.json`; do not delete it while the bot has work.
9. Offer to add the user's own email for translation to `~/Apps/scribe/config.json`; say that the text goes to MyMemory.

At the end, say what works, what you did not check and how to turn the bot off.
