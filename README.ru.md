# Свой Telegram-бот: скачивает видео и делает расшифровку

[English](README.md) · **Русский**

Присылаешь ссылку своему боту в Telegram и получаешь видео файлом или его текст с переводом. Бот работает на твоём Mac, сервер арендовать не нужно. Автор — **Александр Крофт (Alexander Croft)**: это вычищенная версия бота, которым я пользуюсь сам.

## Что умеет

- **Режим «скачать».** Ссылка из YouTube, Instagram, TikTok, Threads или открытого Telegram-канала возвращается в чат файлом.
- **Режим «расшифровка».** Бот берёт звук, переводит речь в текст и добавляет перевод, если запись на другом языке.
- **Кнопка Scribe** под каждым файлом: получить текст того, что только что скачал.
- Отвечает только владельцу.

```text
Telegram ──ссылка──▶ bot.py на твоём Mac
                       ├─▶ The TET   скачивает видео или звук
                       └─▶ SCRIBE    речь → текст (Whisper), затем перевод
Telegram ◀──файл или текст──┘
```

## Что нужно

- Mac на Apple Silicon, включённый, пока пользуешься ботом
- [Homebrew](https://brew.sh)
- [The TET](https://github.com/alexandercroft/the-tet/blob/main/README.ru.md) и [SCRIBE](https://github.com/alexandercroft/scribe/blob/main/README.ru.md), оба бесплатные
- около 3 ГБ под модель Whisper

**Простой путь:** открой Claude Code или Codex и напиши: `Поставь мне этого бота по AGENTS.md: https://github.com/alexandercroft/telegram-media-bot`. Самому останется создать бота в Telegram и вставить токен в файл.

## Установка

### 1. Создай бота в Telegram

Открой [@BotFather](https://t.me/BotFather), отправь `/newbot`, придумай имя и юзернейм. В ответ придёт **токен**.

Токен — это пароль от бота. Не публикуй его, не отправляй в чат с нейросетью, не клади в git. Если утёк, отправь BotFather команду `/revoke`.

### 2. Поставь две программы

Держи всё в папке `~/Apps`: в Документах, Загрузках и на Рабочем столе macOS может блокировать фоновые программы.

```bash
brew install python ffmpeg git
mkdir -p ~/Apps && cd ~/Apps
git clone https://github.com/alexandercroft/the-tet.git
git clone https://github.com/alexandercroft/scribe.git
git clone https://github.com/alexandercroft/telegram-media-bot.git
/opt/homebrew/bin/python3 -m pip install --break-system-packages mlx-whisper
```

Запусти каждую по одному разу и проверь. Остановить — Ctrl+C.

```bash
~/Apps/the-tet/run.sh     # первый запуск ставит свои пакеты; потом вставь ссылку на http://127.0.0.1:8900
~/Apps/scribe/run.sh      # потом дай короткий файл на http://localhost:8930; на первом скачается модель
```

### 3. Поставь бота

```bash
cd ~/Apps/telegram-media-bot
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp config.example.json config.json
chmod 600 config.json
```

### 4. Заполни config.json

| Поле | Что вписать |
|---|---|
| `token` | токен от BotFather |
| `owner_id` | твой числовой Telegram ID; пока оставь `null` |
| `language` | язык сообщений бота: `ru` или `en` |
| `translate_to` | язык перевода, например `ru` или `en`; `null` выключает перевод |
| `tet_dir` | папка с The TET |
| `scribe_url` | не меняй |

### 5. Узнай свой ID

Запусти SCRIBE в одном окне терминала, бота — в другом:

```bash
~/Apps/scribe/run.sh
```

```bash
cd ~/Apps/telegram-media-bot && venv/bin/python bot.py
```

Напиши боту что угодно. Он ответит твоим Telegram ID. Впиши число в `owner_id`, останови бота через Ctrl+C и запусти снова. Пришли ссылку: должен прийти файл.

### 6. Подключи свой email для перевода

Перевод идёт через бесплатный сервис MyMemory: 5 000 знаков в день без email и 50 000 с ним. Впиши свой адрес в `~/Apps/scribe/config.json`:

```json
{ "mymemory_email": "you@example.com" }
```

Подробности и замены — в [описании SCRIBE](https://github.com/alexandercroft/scribe/blob/main/README.ru.md#перевод-подключи-свой-email).

### 7. Включи автозапуск

Останови SCRIBE и бота, затем выполни:

```bash
./autostart.sh
```

Теперь macOS сама запускает SCRIBE и бота при входе и поднимает их после сбоя. Сторож раз в три минуты проверяет, что бот жив: после сна Mac он может зависнуть, не упав.

`./autostart.sh --remove` выключает автозапуск. `./autostart.sh --print` только показывает файлы служб в папке `build`. После правки `config.json` запусти `./autostart.sh` ещё раз.

## Ограничения и приватность

- **50 МБ.** Больше Telegram от бота не принимает. Такие файлы остаются в `~/Downloads/telegram-media-bot`, путь бот пришлёт.
- **Mac не должен спать.** Пока он спит, бот молчит. Ссылки ждут на диске в `queue.json`: после перезапуска или обрыва сети бот продолжит с того же места.
- **Что уходит с компьютера.** Файлы и тексты идут через Telegram. Для перевода текст отправляется в MyMemory. Речь распознаётся на твоём Mac.
- **Куки.** The TET может читать куки Chrome для постов, где нужен вход, кроме Instagram: там твой аккаунт не используется. За автоматический доступ площадка может ограничить аккаунт, поэтому не используй тот, который страшно потерять.
- Скачивай только то, на что у тебя есть право.

## Если не работает

| Что видишь | Что сделать |
|---|---|
| Бот молчит | Mac не спит? Посмотри `~/Library/Logs/com.telegram-media-bot.bot.log` |
| `Conflict: terminated by other getUpdates request` | С одним токеном запущены две копии. Останови одну |
| `SCRIBE is not responding` | Запусти SCRIBE и открой http://localhost:8930 |
| `The TET: No such file` | Проверь `tet_dir` и один раз запусти `~/Apps/the-tet/run.sh` |
| Площадка перестала скачиваться | `~/Apps/the-tet/venv/bin/pip install -U yt-dlp` |
| `Без перевода` | Кончился дневной лимит: добавь email или подожди до завтра |

## Что проверено

24.12.2026 на macOS с Apple Silicon: загрузка ролика с YouTube, расшифровка, перевод, повтор после сбоя отправки, файл больше лимита, битая ссылка и чужой человек в боте. The TET и SCRIBE были настоящие, вместо Telegram стояла заглушка. Бот, которым я пользуюсь каждый день, устроен так же, но сам этот упрощённый код неделями ещё не работал. Файлы служб проходят проверку формата Apple; установка через `autostart.sh` не проверялась. Если что-то сломается, напиши в Issues.

## Другие инструменты автора

- [The TET](https://github.com/alexandercroft/the-tet/blob/main/README.ru.md) — скачивает медиа из YouTube, Instagram, TikTok, Threads и Telegram
- [SCRIBE](https://github.com/alexandercroft/scribe/blob/main/README.ru.md) — переводит аудио и видео в текст прямо на Mac
- [WASH](https://github.com/alexandercroft/wash/blob/main/README.ru.md) — убирает координаты, метаданные и C2PA из фото и видео на твоём Mac
- [Монтаж видео с нейросетью](https://github.com/alexandercroft/ai-video-editing/blob/main/README.ru.md) — как монтировать с Claude Code или Codex
- [Все инструменты](https://github.com/alexandercroft)

## Автор

**Александр Крофт (Alexander Croft)** — блогер и преподаватель: Reels, личный бренд и нейросети для контента.

[alexandercroft.com](https://alexandercroft.com) · [YouTube](https://www.youtube.com/channel/UCBrvDDFaPYonf-a8apTNDpA) · [Telegram](https://t.me/alexandercroft1) · [Instagram](https://instagram.com/alexandercroft)

## Лицензия

[MIT](LICENSE)
