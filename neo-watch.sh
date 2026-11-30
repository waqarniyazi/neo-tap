#!/bin/zsh
# Make sure NeoSapien runs through the neo-tap proxy.
# - `neo-watch.sh open`  : launch NeoSapien through the proxy (restarting it if needed).
# - no args (launchd, every 10 s): if NeoSapien started < 90 s ago WITHOUT the proxy
#   (login item, Dock click), relaunch it through the proxy. Older sessions are left
#   alone so a recording is never cut.
PORT=8899
APP=/Applications/NeoSapien.app
BIN="$APP/Contents/MacOS/NeoSapien"
FLAGS=(--proxy-server=http://127.0.0.1:$PORT --ignore-certificate-errors)

nc -z 127.0.0.1 $PORT 2>/dev/null || exit 0   # proxy down: app would lose network, so don't touch it

pid=$(pgrep -f "^$BIN" | head -1)
if [[ -z $pid ]]; then
  [[ $1 == open ]] && open -a "$APP" --args $FLAGS
  exit 0
fi
ps -o args= -p $pid | grep -q -- --proxy-server && exit 0   # already tapped

if [[ $1 != open ]]; then
  et=$(ps -o etime= -p $pid | tr -d ' ')          # [[dd-]hh:]mm:ss
  [[ $et == *-* || $et == *:*:* ]] && exit 0
  (( ${et%%:*} * 60 + ${et##*:} > 90 )) && exit 0
fi

echo "$(date) relaunching NeoSapien $pid through proxy"
osascript -e 'tell application "NeoSapien" to quit' 2>/dev/null
for _ in {1..20}; do kill -0 $pid 2>/dev/null || break; sleep 0.5; done
kill -0 $pid 2>/dev/null && kill $pid && sleep 2
open -a "$APP" --args $FLAGS
