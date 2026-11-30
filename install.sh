#!/bin/zsh
# neo-tap installer (macOS). Safe to re-run; it replaces any earlier install.
#   ./install.sh          install / update
#   ./install.sh remove   uninstall (recordings are kept)
set -e
DIR=${0:A:h}
LA=~/Library/LaunchAgents
APP=/Applications/NeoSapien.app

for label in com.neotap.proxy com.neotap.watch; do
  launchctl bootout gui/$UID/$label 2>/dev/null || true
  # bootout is async; bootstrapping before it finishes fails with "Input/output error"
  for _ in {1..20}; do launchctl print gui/$UID/$label >/dev/null 2>&1 || break; sleep 0.5; done
  rm -f $LA/$label.plist
done
if [[ $1 == remove ]]; then
  # relaunch NeoSapien without the proxy, otherwise it has no network until restarted
  if pgrep -f "^$APP/Contents/MacOS/NeoSapien .*--proxy-server" >/dev/null; then
    osascript -e 'tell application "NeoSapien" to quit' 2>/dev/null || true
    sleep 3; open -a "$APP"
  fi
  echo "neo-tap removed. Your recordings are still in ~/Documents/NeoSapien Recordings"
  exit 0
fi

[[ $(uname) == Darwin ]] || { echo "neo-tap only supports macOS"; exit 1; }
[[ -d $APP ]] || { echo "NeoSapien is not installed in /Applications. Install it first."; exit 1; }

# Homebrew (Apple Silicon: /opt/homebrew, Intel: /usr/local)
for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [[ -x $b ]] && eval "$($b shellenv)" && break; done
command -v brew >/dev/null || { echo "Homebrew is required: https://brew.sh — install it, then re-run ./install.sh"; exit 1; }
command -v mitmdump >/dev/null || brew install mitmproxy
command -v ffmpeg >/dev/null || brew install ffmpeg
MITMDUMP=$(command -v mitmdump)
PATH_ENV="$(brew --prefix)/bin:/usr/bin:/bin:/usr/sbin:/sbin"

chmod +x "$DIR/neo-watch.sh"
mkdir -p $LA ~/Library/Logs ~/Documents/NeoSapien\ Recordings

cat > $LA/com.neotap.proxy.plist <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.neotap.proxy</string>
  <key>ProgramArguments</key><array>
    <string>$MITMDUMP</string>
    <string>--listen-host</string><string>127.0.0.1</string>
    <string>-p</string><string>8899</string>
    <string>-s</string><string>$DIR/neo_tap.py</string>
    <string>--set</string><string>flow_detail=1</string>
  </array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>$PATH_ENV</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/neo-tap.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/neo-tap.log</string>
</dict></plist>
EOF

cat > $LA/com.neotap.watch.plist <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.neotap.watch</string>
  <key>ProgramArguments</key><array><string>$DIR/neo-watch.sh</string></array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>$PATH_ENV</string></dict>
  <key>StartInterval</key><integer>10</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/neo-tap-watch.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/neo-tap-watch.log</string>
</dict></plist>
EOF

launchctl bootstrap gui/$UID $LA/com.neotap.proxy.plist
launchctl bootstrap gui/$UID $LA/com.neotap.watch.plist

for _ in {1..30}; do nc -z 127.0.0.1 8899 2>/dev/null && break; sleep 0.5; done
nc -z 127.0.0.1 8899 2>/dev/null || { echo "proxy did not start; see ~/Library/Logs/neo-tap.log"; exit 1; }
"$DIR/neo-watch.sh" open   # (re)launch NeoSapien through the tap
echo "neo-tap installed. Recordings -> ~/Documents/NeoSapien Recordings"
echo "Keep this folder where it is ($DIR): the background services run from it."
