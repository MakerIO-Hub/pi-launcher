#!/bin/bash
sleep 2
OUT=$(DISPLAY=:0 xrandr --query | awk '/ connected/{name=$1} /\*/{print name, $1; exit}')
NAME=$(echo "$OUT" | awk '{print $1}')
RES=$(echo "$OUT" | awk '{print $2}')
W=${RES%%x*}
if [[ "$NAME" == HDMI* ]] && [ -n "$W" ] && [ "$W" -gt 1920 ]; then
  DISPLAY=:0 xrandr --output "$NAME" --mode 1920x1080 --rate 60 2>/dev/null || DISPLAY=:0 xrandr --output "$NAME" --mode 1920x1080 2>/dev/null
fi
