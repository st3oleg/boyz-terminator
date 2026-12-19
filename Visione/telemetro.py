"""Estrae i ritorni del semipiano anteriore e i tempi MKV per il telemetro offline."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess

import imageio_ffmpeg


def tempi_video(src):
    # I CSV di OpenCV possono partire da zero anche se il primo PTS è positivo.
    lines = subprocess.check_output([
        imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-copyts", "-i", str(src),
        "-map", "0:v:0", "-c", "copy", "-f", "framecrc", "-"
    ], text=True).splitlines()
    tick = Fraction(next(line.split(":")[1].strip() for line in lines if line.startswith("#tb 0:")))
    return [round(int(line.split(",")[2]) * tick * 1000)
            for line in lines if line.startswith("0,")]


def prepara_lidar(src, dest, n):
    base = src.name.removesuffix("-video.mkv")
    meta = src.with_name(base + ".json")
    scans = src.with_name(base + "-lidar.jsonl")
    if not meta.exists() or not scans.exists():
        return False
    capture = json.loads(meta.read_bytes()).get("capture")
    if not capture or not capture["lidar"]["saved"]:
        return False
    if not base.endswith(capture["id"]):
        raise ValueError(f"{src}: ID acquisizione diverso")
    times = tempi_video(src)
    if len(times) != n or n != capture["video"]["frames"] or times != sorted(times):
        raise ValueError(f"{src}: sequenza video non allineata")
    origin = capture["video"]["time_origin"]
    packets = []
    with scans.open("rb") as stream:
        for line in stream:
            packet = json.loads(line)
            t = round((packet["timestamp"] - origin) * 1000)
            if packets and t < packets[-1][0]:
                raise ValueError(f"{scans}: orologio non monotono")
            front = [[round(a if a <= 90 else a-360, 4), d, c]
                     for a,d,c in packet["samples"]
                     if (0 <= a <= 90 or 270 <= a < 360) and d > 80]
            packets.append([t, front])
    if len(packets) != capture["lidar"]["packets"]:
        raise ValueError(f"{scans}: pacchetti mancanti")
    payload = dict(times=times, packets=packets, error=capture["lidar"].get("error"))
    dest.write_text("window.datiTelemetro=" + json.dumps(payload, separators=(",", ":"), allow_nan=False) + ";", encoding="utf8")
    return True
