# Installing neo-tap (instructions for AI coding agents)

You are installing neo-tap for the user on their Mac. It keeps a local copy of every NeoSapien desktop recording. README.md explains how it works. Follow these steps in order and report the result of each.

1. **Preconditions.** Run each check. If one fails, stop and tell the user what to do:
   - `uname` prints `Darwin`, so this is macOS.
   - `ls -d /Applications/NeoSapien.app` succeeds, so NeoSapien is installed. If not, the user must install it first.
   - `/opt/homebrew/bin/brew --version || /usr/local/bin/brew --version` succeeds, so Homebrew is installed. If not, give the user the one-line installer from https://brew.sh. It needs their password, so they must run it themselves (in Claude Code they can type `! <command>`).
2. **Get the code.** Use `git clone https://github.com/waqarniyazi/neo-tap ~/neo-tap`. If `~/neo-tap` already exists, run `git -C ~/neo-tap pull` instead. Do not move the folder afterwards: the background services run from it.
3. **Install.** Run `~/neo-tap/install.sh`. It installs `mitmproxy` and `ffmpeg` with Homebrew, registers two Launch Agents, and restarts NeoSapien through the proxy. Before running it, tell the user that NeoSapien will restart and must not be recording at that moment.
4. **Verify.** All of these must pass:
   - `nc -z 127.0.0.1 8899 && echo up` prints `up`, so the proxy is listening.
   - `launchctl list | grep neotap` shows both `com.neotap.proxy` and `com.neotap.watch`.
   - Within about 15 s, `ps -axo args | grep -c "[N]eoSapien.*--proxy-server"` is at least 1, so the app is tapped.
   - `python3 ~/neo-tap/test_mux.py` prints `ok: ... 7.0xs`.
5. **Tell the user** to make a 10–20 s test recording in NeoSapien and stop it. After about 70 s, check that `~/Documents/NeoSapien Recordings/<newest folder>/recording.m4a` exists and that `ffprobe -v error -show_entries format=duration -of csv=p=0 <that file>` is close to the length they recorded.

Uninstall: `~/neo-tap/install.sh remove`. Recordings are kept.

If something fails, read `~/Library/Logs/neo-tap.log` and `~/Library/Logs/neo-tap-watch.log` before changing anything. Never edit files in `/Applications/NeoSapien.app`.
