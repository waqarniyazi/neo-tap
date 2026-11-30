# neo-tap

**Keep your own copy of every NeoSapien desktop recording, automatically.**

The NeoSapien Mac app records your meetings, sends the audio to NeoSapien's servers, and shows you a transcript and summary. It never leaves an audio file on your Mac. neo-tap fixes that: once installed, every recording also lands in

```
~/Documents/NeoSapien Recordings/<date time>/recording.m4a
```

You keep using NeoSapien exactly as before. You don't need to open anything or click anything.

---

## Install

You need a Mac with **NeoSapien** in `/Applications` and **[Homebrew](https://brew.sh)**.

### Option A: let your AI agent do it (Claude Code or Codex)

Open Claude Code or Codex in any folder and paste:

> Install neo-tap on this Mac from https://github.com/waqarniyazi/neo-tap — clone it and follow its AGENTS.md.

The agent clones the repo to `~/neo-tap`, runs the installer, and checks that it works. It will ask before running commands if your agent is set up that way.

### Option B: by hand (2 minutes)

Open **Terminal** and run:

```bash
git clone https://github.com/waqarniyazi/neo-tap ~/neo-tap
~/neo-tap/install.sh
```

The installer:

1. installs `mitmproxy` and `ffmpeg` with Homebrew, if you don't have them;
2. sets up two small background services (explained below), which start by themselves every time you log in;
3. restarts NeoSapien so it goes through neo-tap.

That's it. Make a short test recording (10–20 s), stop it, wait about a minute, then open `~/Documents/NeoSapien Recordings`.

> Keep the `~/neo-tap` folder where it is. The background services run the scripts from that folder.

**Update:** `cd ~/neo-tap && git pull && ./install.sh`
**Uninstall:** `~/neo-tap/install.sh remove` (your recordings are kept)

---

## What you get

One folder per recording session:

```
~/Documents/NeoSapien Recordings/
└── 2026-11-30 16.35.43/
    ├── recording.m4a         ← play this (made ~1 min after you stop)
    ├── recording.ogg         ← same audio, updated live every 5 s while recording
    ├── chunks/               ← the raw 5-second pieces, exactly as NeoSapien sent them
    ├── memory_id.txt         ← NeoSapien's ID for this note (links it to the app)
    └── calendar_event_id.txt ← only if the recording was tied to a calendar event
```

The audio is mic + system audio mixed together. That's exactly what NeoSapien transcribes: 16 kHz mono speech quality.

---

## How it works

### 1. What NeoSapien does on its own

We worked this out by reading the app's code. NeoSapien is an Electron app, so its code ships as JavaScript inside the app bundle.

1. **Capture.** A small helper program inside the app (`SystemAudioTap`) records your Mac's system audio (the other people on the call). The app also records your microphone.
2. **Mix and compress.** The app mixes the two and compresses them with the **Opus** codec (the same codec WhatsApp and Zoom use for voice).
3. **Upload every 5 seconds.** Every 5 seconds it sends the newest piece of audio to NeoSapien's server (`POST …/upload_audio/`). It also sends a "start" message when you begin and an "end" message when you stop (`POST …/events/`).
4. **Transcribe on the server.** All transcription and summarising happen on NeoSapien's servers, not on your Mac. The app just waits for the result and shows it.

So the audio only exists on your Mac for a moment before it's uploaded, and nothing is ever saved as a file.

### 2. Where neo-tap fits in

neo-tap is a **local proxy**: a small program on your own Mac that NeoSapien's internet traffic passes through on its way out. Think of it as a photocopier placed in the mail slot. Every letter still goes out unchanged, but neo-tap keeps a copy of the ones that contain audio.

```mermaid
flowchart LR
    subgraph Mac["Your Mac"]
        A["NeoSapien app<br/>(mic + system audio → Opus)"]
        P["neo-tap proxy<br/>127.0.0.1:8899"]
        F[("~/Documents/<br/>NeoSapien Recordings")]
    end
    S["NeoSapien servers<br/>(transcription)"]
    A -- "5-second audio pieces" --> P
    P -- "forwarded unchanged" --> S
    P -- "copy" --> F
```

For each piece of audio that passes through, neo-tap:

1. **saves the raw piece** to `chunks/` exactly as sent;
2. **unpacks the Opus audio packets** inside it (each packet is preceded by a 4-byte length, which is how NeoSapien bundles them);
3. **rebuilds `recording.ogg`** by putting every packet received so far, in time order, into a standard Ogg audio file. The file stays playable even while you're still recording;
4. when the **"end"** message arrives, it waits 60 seconds for any late pieces, then converts the recording to **`recording.m4a`** with ffmpeg so it plays anywhere (QuickTime, iPhone, WhatsApp, etc.).

Everything else NeoSapien sends (login, transcripts, sync) passes straight through and is not stored.

### 3. What runs in the background

The installer registers two macOS **Launch Agents**. These are the standard Mac mechanism for background helpers, and they start automatically when you log in.

| Service | What it does | Log file |
|---|---|---|
| `com.neotap.proxy` | Runs the proxy (`mitmdump` with `neo_tap.py`) on `127.0.0.1:8899`, which only your own Mac can reach. macOS restarts it if it ever stops. | `~/Library/Logs/neo-tap.log` |
| `com.neotap.watch` | Every 10 s, runs `neo-watch.sh`, which checks whether NeoSapien was just opened *without* the proxy (for example at login, or from the Dock). If so, it quietly restarts NeoSapien with the proxy turned on. It only does this in the first 90 s after the app opens, so **it never interrupts a recording in progress**. | `~/Library/Logs/neo-tap-watch.log` |

**How NeoSapien is told to use the proxy:** it's started with two standard Chromium flags. NeoSapien itself is never modified:

- `--proxy-server=http://127.0.0.1:8899`: send traffic through neo-tap;
- `--ignore-certificate-errors`: accept neo-tap's stand-in security certificate, so neo-tap can read the encrypted (HTTPS) uploads.

### 4. Files in this repo

| File | Purpose |
|---|---|
| `neo_tap.py` | The proxy add-on: spots audio uploads, saves them, and builds `recording.ogg` / `.m4a`. |
| `neo-watch.sh` | Makes sure NeoSapien always runs through the proxy (see above). |
| `install.sh` | Installs dependencies and the two background services; `remove` uninstalls them. |
| `test_mux.py` | Self-check: builds a 7 s test sound, packs it the way NeoSapien does, and confirms neo-tap rebuilds it to the right length. Run with `python3 test_mux.py`. |

---

## Is it safe?

- **Your recordings stay on your Mac.** neo-tap never sends anything anywhere. It only copies what NeoSapien was already sending.
- **NeoSapien works exactly as before.** Uploads are forwarded byte-for-byte, so transcripts and summaries are unaffected.
- **The certificate trade-off.** `--ignore-certificate-errors` applies only to the NeoSapien app, and NeoSapien only talks to neo-tap on your own Mac. neo-tap itself *does* check the real certificates of NeoSapien's servers before forwarding, so the connection to the internet stays verified. Other apps and browsers are not affected.
- **If the proxy is down,** the watcher stops relaunching NeoSapien through it. If NeoSapien was already using the proxy, it can't reach the internet until you quit and reopen it. Uploads are queued inside NeoSapien and retried, so nothing is lost.
- **Consent.** Recordings contain other people's voices. Follow your company's and your local laws' rules on recording calls, the same as you would for NeoSapien itself.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| No new folder after a recording | Check NeoSapien is running through the proxy: `ps aux \| grep -c "NeoSapien.*proxy-server"` should be ≥ 1. If not, quit NeoSapien and reopen it; the watcher handles the rest. |
| Folder exists but no `recording.m4a` | It's made about 60 s after you stop. `recording.ogg` is there right away (play it in VLC or a browser). |
| NeoSapien says it's offline | The proxy isn't running. Check `tail ~/Library/Logs/neo-tap.log`, then re-run `~/neo-tap/install.sh`. |
| Is the proxy running? | `nc -z 127.0.0.1 8899 && echo up` |
| Recording much shorter than expected | Look at `~/Library/Logs/neo-tap.log` for errors. A NeoSapien update may have changed its upload format; open an issue with the log. |

---

## Limitations

- macOS only. Tested with NeoSapien desktop **1.4.3** on macOS 15 (Apple Silicon). Intel Macs should work but are untested.
- Only recordings made in the **desktop app** are captured. Recordings from the NeoSapien wearable or phone app never pass through your Mac.
- Audio quality is what NeoSapien uploads: 16 kHz mono at 16 kbps. Clear for speech, not studio quality.
- If NeoSapien changes how it uploads audio in a future version, neo-tap may need an update.
- Unofficial; not affiliated with NeoSapien.
