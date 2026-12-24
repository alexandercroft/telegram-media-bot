#!/bin/bash
# Starts SCRIBE, the bot and its watchdog at login and keeps them running.
#   ./autostart.sh            install
#   ./autostart.sh --remove   remove
#   ./autostart.sh --print    write the service files to ./build and change nothing
set -euo pipefail
cd "$(dirname "$0")"
DIR="$PWD"
SCRIBE_DIR="${SCRIBE_DIR:-$HOME/Apps/scribe}"
AGENTS="$HOME/Library/LaunchAgents"
[ "${1:-}" = "--print" ] && AGENTS="$DIR/build"
DOMAIN="gui/$(id -u)"
PREFIX="com.telegram-media-bot"

stop() { launchctl bootout "$DOMAIN/$PREFIX.$1" 2>/dev/null || true; }

if [ "${1:-}" = "--remove" ]; then
  for name in watchdog bot scribe; do
    stop "$name"
    rm -f "${AGENTS:?}/${PREFIX:?}.${name:?}.plist"
  done
  echo "Removed."
  exit
fi

case "$DIR/ $SCRIBE_DIR/" in
  *"$HOME/Documents/"*|*"$HOME/Desktop/"*|*"$HOME/Downloads/"*)
    echo "Move the bot and SCRIBE out of Documents, Desktop and Downloads: macOS may block background services there." >&2
    [ "${1:-}" = "--print" ] || exit 1;;
esac

service() { # name, working folder, extra key, command...
  local name="$1" folder="$2" extra="$3"; shift 3
  local file="$AGENTS/$PREFIX.$name.plist" log="$HOME/Library/Logs/$PREFIX.$name.log" arg args=""
  for arg in "$@"; do args="$args<string>$arg</string>"; done
  mkdir -p "$AGENTS" "$HOME/Library/Logs"
  cat > "$file" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$PREFIX.$name</string>
  <key>ProgramArguments</key><array>$args</array>
  <key>WorkingDirectory</key><string>$folder</string>
  <key>EnvironmentVariables</key><dict>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>RunAtLoad</key><true/>
  $extra
  <key>StandardOutPath</key><string>$log</string>
  <key>StandardErrorPath</key><string>$log</string>
</dict></plist>
PLIST
  plutil -lint "$file"
  if [ "$AGENTS" = "$DIR/build" ]; then return; fi
  stop "$name"
  for _ in 1 2 3 4 5; do
    if launchctl bootstrap "$DOMAIN" "$file" 2>/dev/null; then return; fi
    sleep 1   # the old copy is still shutting down
  done
  echo "Could not start $name. Log: $log" >&2
  exit 1
}

ALIVE="<key>KeepAlive</key><true/>"
if [ "${1:-}" != "--print" ] && [ ! -f "$AGENTS/$PREFIX.scribe.plist" ] \
   && curl -s -o /dev/null -m 2 http://127.0.0.1:8930/; then
  echo "SCRIBE is already running on port 8930. Close it and run this script again." >&2
  exit 1
fi
service scribe "$SCRIBE_DIR" "$ALIVE" /opt/homebrew/bin/python3 "$SCRIBE_DIR/server.py"
service bot "$DIR" "$ALIVE" "$DIR/venv/bin/python" "$DIR/bot.py"
service watchdog "$DIR" "<key>StartInterval</key><integer>180</integer>" /bin/sh "$DIR/watchdog.sh"
echo "Done."
