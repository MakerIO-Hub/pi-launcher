#!/bin/bash
PROF="$1"
URL="$2"
shift 2

HDMI_OUT=$(DISPLAY=:0 xrandr --query | awk '/^HDMI.* connected/{print $1; exit}')
PREV_MODE=""
if [ -n "$HDMI_OUT" ]; then
  PREV_MODE=$(DISPLAY=:0 xrandr --query | awk -v o="$HDMI_OUT" '$1==o{f=1;next} f&&/^[^ ]/{exit} f&&/\*/{print $1; exit}')
  DISPLAY=:0 xrandr --output "$HDMI_OUT" --mode 1280x720 --rate 60 2>/dev/null || DISPLAY=:0 xrandr --output "$HDMI_OUT" --mode 1280x720 2>/dev/null
fi

PREF="$PROF/Default/Preferences"
if [ -f "$PREF" ]; then
  python3 -c '
import json, sys
p = sys.argv[1]
try:
    d = json.load(open(p))
    d.get("browser", {}).pop("window_placement", None)
    json.dump(d, open(p, "w"))
except Exception:
    pass
' "$PREF"
fi

CHILD_PID=""
cleanup() {
  [ -n "$CHILD_PID" ] && kill "$CHILD_PID" 2>/dev/null
  if [ -n "$HDMI_OUT" ] && [ -n "$PREV_MODE" ]; then
    DISPLAY=:0 xrandr --output "$HDMI_OUT" --mode "$PREV_MODE" 2>/dev/null
  fi
}
trap cleanup EXIT INT TERM

/usr/bin/chromium \
  --kiosk \
  --noerrdialogs \
  --disable-infobars \
  --disable-session-crashed-bubble \
  --ignore-gpu-blocklist \
  --enable-gpu-rasterization \
  --user-data-dir="$PROF" \
  "$@" \
  "$URL" &
CHILD_PID=$!
wait "$CHILD_PID"
