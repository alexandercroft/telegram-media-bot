#!/bin/sh
# Restarts the bot when its heartbeat is older than 5 minutes, for example after the Mac wakes up.
HEARTBEAT="$HOME/Library/Logs/telegram-media-bot.heartbeat"
[ -f "$HEARTBEAT" ] || exit 0
age=$(( $(date +%s) - $(cat "$HEARTBEAT") ))
if [ "$age" -gt 300 ]; then
  echo "$(date '+%Y-%m-%d %H:%M:%S') restart: heartbeat is ${age}s old"
  launchctl kickstart -k "gui/$(id -u)/com.telegram-media-bot.bot"
fi
