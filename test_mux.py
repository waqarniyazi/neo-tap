"""Self-check: real Opus packets -> NeoSapien wire format -> our Ogg muxer -> ffprobe duration."""
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from neo_tap import mux_ogg, split_frames  # noqa: E402

d = Path(tempfile.mkdtemp())
src = d / "src.ogg"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=440:d=7",
                "-ar", "16000", "-ac", "1", "-c:a", "libopus", "-b:a", "16k", str(src)], check=True)

# minimal Ogg demux to pull packets back out of ffmpeg's file
data, i, packets, cur = src.read_bytes(), 0, [], b""
while i < len(data):
    nseg = data[i + 26]
    lace = data[i + 27 : i + 27 + nseg]
    j = i + 27 + nseg
    for l in lace:
        cur += data[j : j + l]
        j += l
        if l < 255:
            packets.append(cur)
            cur = b""
    i = j
packets = packets[2:]  # drop OpusHead/OpusTags

wire = b"".join(struct.pack(">I", len(p)) + p for p in packets)  # what /upload_audio/ carries
assert split_frames(wire) == packets
assert split_frames(wire + b"\x00\x00\x01\x00garbage") == packets  # truncated tail tolerated

out = d / "out.ogg"
out.write_bytes(mux_ogg(split_frames(wire)))
dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                     "-of", "csv=p=0", str(out)]).decode())
subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-f", "null", "-"], check=True)  # decodes cleanly
assert abs(dur - 7.0) < 0.1, dur
print(f"ok: {len(packets)} packets, {dur:.2f}s")
