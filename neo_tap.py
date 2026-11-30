"""mitmproxy addon: keep a local copy of every NeoSapien desktop recording.

The app POSTs 5 s bundles to <backend>/upload_audio/ (multipart, field `audio_file`):
each bundle is raw Opus packets (16 kHz mono, WebCodecs default framing), each
prefixed by a 4-byte big-endian length. Session start/end arrive as JSON POSTs
to <backend>/events/. Traffic is passed through unchanged.

Output: ~/Documents/NeoSapien Recordings/<session>/{chunks/, recording.ogg, recording.m4a, memory_id.txt}
"""
import json
import os
import shutil
import struct
import subprocess
import threading
import time
from pathlib import Path

OUT = Path(os.environ.get("NEO_TAP_OUT", Path.home() / "Documents" / "NeoSapien Recordings"))

# ---- Ogg Opus muxer (RFC 7845) ------------------------------------------------

_CRC = []
for i in range(256):
    r = i << 24
    for _ in range(8):
        r = ((r << 1) ^ 0x04C11DB7) if r & 0x80000000 else (r << 1)
    _CRC.append(r & 0xFFFFFFFF)


def _crc(data: bytes) -> int:
    c = 0
    for b in data:
        c = ((c << 8) ^ _CRC[((c >> 24) ^ b) & 0xFF]) & 0xFFFFFFFF
    return c


def _page(packet: bytes, granule: int, seq: int, flags: int, serial: int = 0x4E454F31) -> bytes:
    lacing = [255] * (len(packet) // 255) + [len(packet) % 255]
    hdr = struct.pack("<4sBBqIIIB", b"OggS", 0, flags, granule, serial, seq, 0, len(lacing)) + bytes(lacing)
    page = bytearray(hdr + packet)
    struct.pack_into("<I", page, 22, _crc(bytes(page)))
    return bytes(page)


def opus_samples_48k(pkt: bytes) -> int:
    """Duration of one Opus packet in 48 kHz samples, from its TOC byte (RFC 6716 §3.1)."""
    config, code = pkt[0] >> 3, pkt[0] & 3
    if config < 12:
        ms10 = (10, 20, 40, 60)[config % 4] * 10
    elif config < 16:
        ms10 = (10, 20)[config % 2] * 10
    else:
        ms10 = (25, 50, 100, 200)[config % 4]
    frames = 1 if code == 0 else 2 if code in (1, 2) else (pkt[1] & 0x3F)
    return frames * ms10 * 48 // 10


def split_frames(blob: bytes) -> list[bytes]:
    out, i = [], 0
    while i + 4 <= len(blob):
        (n,) = struct.unpack_from(">I", blob, i)
        if n == 0 or i + 4 + n > len(blob):
            break  # truncated/corrupt tail: keep what parsed
        out.append(blob[i + 4 : i + 4 + n])
        i += 4 + n
    return out


def mux_ogg(packets: list[bytes], input_rate: int = 16000) -> bytes:
    head = struct.pack("<8sBBHIhB", b"OpusHead", 1, 1, 312, input_rate, 0, 0)
    tags = b"OpusTags" + struct.pack("<I", 7) + b"neo-tap" + struct.pack("<I", 0)
    out = [_page(head, 0, 0, 0x02), _page(tags, 0, 1, 0)]
    granule = 0
    for n, pkt in enumerate(packets):
        granule += opus_samples_48k(pkt)
        out.append(_page(pkt, granule, n + 2, 0x04 if n == len(packets) - 1 else 0))
    return b"".join(out)


# ---- session handling ---------------------------------------------------------

def _rebuild(session: Path) -> None:
    chunks = sorted((session / "chunks").glob("*.bin"), key=lambda p: int(p.stem))
    packets = [f for c in chunks for f in split_frames(c.read_bytes())]
    if packets:
        tmp = session / "recording.ogg.tmp"
        tmp.write_bytes(mux_ogg(packets))
        tmp.replace(session / "recording.ogg")


def _to_m4a(session: Path) -> None:
    ogg = session / "recording.ogg"
    if ogg.exists():
        subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-y", "-loglevel", "error", "-i", str(ogg),
                        "-c:a", "aac", "-b:a", "64k", str(session / "recording.m4a")], check=False)


def parse_multipart(content_type: str, body: bytes) -> dict[bytes, bytes]:
    """Byte-exact multipart/form-data parser (mitmproxy's multipart_form drops bytes from binary parts)."""
    boundary = content_type.split("boundary=", 1)[1].split(";")[0].strip().strip('"').encode()
    out = {}
    for part in body.split(b"--" + boundary)[1:]:
        if part.startswith(b"--"):
            break  # closing delimiter
        head, sep, data = part.partition(b"\r\n\r\n")
        if not sep or not data.endswith(b"\r\n"):
            continue
        name = head.split(b'name="', 1)[1].split(b'"', 1)[0] if b'name="' in head else b""
        out[name] = data[:-2]  # only the CRLF that precedes the next delimiter
    return out


class NeoTap:
    def __init__(self):
        self.session: Path | None = None
        self.lock = threading.Lock()

    def _new_session(self) -> Path:
        s = OUT / time.strftime("%Y-%m-%d %H.%M.%S")
        (s / "chunks").mkdir(parents=True, exist_ok=True)
        self.session = s
        return s

    def request(self, flow):
        req = flow.request
        if req.method != "POST":
            return
        if req.path.split("?")[0].endswith("/upload_audio/"):
            form = parse_multipart(req.headers.get("content-type", ""), req.content or b"")
            audio = form.get(b"audio_file")
            if not audio:
                return
            ts = (form.get(b"timestamp") or str(int(time.time() * 1000)).encode()).decode()
            with self.lock:
                s = self.session or self._new_session()
                (s / "chunks" / f"{int(ts)}.bin").write_bytes(audio)  # same ts on retry overwrites
                ev = form.get(b"calendar_event_id")
                if ev:
                    (s / "calendar_event_id.txt").write_bytes(ev)
                _rebuild(s)
            flow.metadata["neo_session"] = str(s)
        elif req.path.split("?")[0].endswith("/events/"):
            try:
                ev = json.loads(req.get_text() or "{}").get("event")
            except ValueError:
                return
            with self.lock:
                if ev == "start":
                    self._new_session()
                elif ev == "end" and self.session:
                    # queued tail chunks can land after "end"; convert once they have
                    threading.Timer(60, _to_m4a, args=(self.session,)).start()

    def responseheaders(self, flow):
        # Firestore listen / Ask-Neo are long-lived streams; buffering them would stall the app.
        if not flow.request.path.split("?")[0].endswith("/upload_audio/"):
            flow.response.stream = True

    def response(self, flow):
        s = flow.metadata.get("neo_session")
        if s and flow.response and flow.response.status_code == 200:
            try:
                mid = json.loads(flow.response.get_text() or "{}").get("memory_id")
            except ValueError:
                return
            if mid:
                Path(s, "memory_id.txt").write_text(mid)


addons = [NeoTap()]
