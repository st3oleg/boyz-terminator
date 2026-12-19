"""Prepara la prova AnelloFilari1 per il browser offline, senza modificare gli originali."""
import base64
import csv
from datetime import datetime
from fractions import Fraction
import gzip
import json
from pathlib import Path
import subprocess

import imageio_ffmpeg

BASE = Path(__file__).resolve().parent
SRC = BASE / "registrazioni" / "Anello_2026-12-17_16-45-12_PWM60"
OUT = BASE / "risultati" / "guida_164512"
BLOCK = 48


def save(name, value):
    path = OUT / (name + ".js")
    tmp = path.with_suffix(".tmp")
    payload = json.dumps(value, separators=(",", ":"), allow_nan=False)
    tmp.write_text(f"window.guidaOffline({payload});\n", encoding="ascii")
    tmp.replace(path)


def frames(src, expected):
    ff = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-copyts", "-i", str(src),
          "-map", "0:v:0", "-c:v", "copy", "-f"]
    lines = subprocess.check_output(ff+["framecrc", "-"], text=True).splitlines()
    tick = Fraction(next(x.split(":")[1].strip() for x in lines if x.startswith("#tb 0:")))
    packets = [x.split(",") for x in lines if x.startswith("0,")]
    times = [round(int(x[2])*tick*1000) for x in packets]
    if len(times) != expected or times != sorted(times):
        raise ValueError("Conteggio o tempi MKV incoerenti")
    # I PTS ripetuti sono validi. Conserva ogni JPEG nell'ordine originale.
    # Numerazione solo per il muxer di estrazione. Il player usa i PTS letti sopra.
    extract = ff[:-1]+["-bsf:v", "setts=pts=N:dts=N", "-f", "data", "-"]
    with subprocess.Popen(extract, stdout=subprocess.PIPE) as proc:
        try:
            for i in range(0, len(times), BLOCK):
                block = []
                for packet in packets[i:i+BLOCK]:
                    size = int(packet[4])
                    data = proc.stdout.read(size)
                    if len(data) != size or not data.startswith(b"\xff\xd8"):
                        raise ValueError("Fotogramma MJPEG incompleto")
                    block.append(base64.b64encode(data).decode("ascii"))
                save(f"video_{i//BLOCK}", dict(index=i//BLOCK, jpeg=block))
            if proc.stdout.read(1) or proc.wait():
                raise ValueError("Estrazione video non completata")
        finally:
            if proc.poll() is None:
                proc.kill()
    return times


def prepare(src=SRC, *, telemetry_only=False):
    if not telemetry_only:
        OUT.mkdir(exist_ok=True, parents=True)
    mission, = src.glob("*.json")
    meta = json.loads(mission.read_bytes())
    cap, full = meta["capture"], meta["full_recording"]
    origin = cap["video"]["time_origin"]

    def ms(t):
        return round((t-origin)*1000)

    with (src/full["drive"]).open(encoding="utf8") as f:
        start, *samples, stop = map(json.loads, f)
    if (start["capture_id"] != cap["id"] or start["sensor_id"] != full["sensor_id"]
            or stop["event"] != "stop" or len(samples) != full["samples"] or stop["dropped"]):
        raise ValueError("Registro guida incompleto o di altra prova")
    reference = start["reference"]
    route = [[p["lat"], p["lon"]] for p in reference["points"]]
    drive = []
    first_sequence = samples[0]["sequence"] if telemetry_only and samples else 0
    for i, s in enumerate(samples):
        if s["sequence"] != first_sequence+i:
            raise ValueError("Sequenza guida interrotta")
        d = s["drive"]
        drive.append(dict(t=ms(s["timestamp"]), pwm=s["pwm"], phase=s["recovery"] or s["phase"],
                          progress=s["progress_m"], age=s["rtcm_age_s"], **d))
    offsets = []
    with (src/full["offsets"]).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            t = ms(datetime.fromisoformat(row["campione_utc"]).timestamp())
            fields = ("sx_m", "dx_m", "scarto_dx_m", "prua_dx_gradi", "rtk_dx_m", "lidar_meno_rtk_m")
            offsets.append(dict(t=t, status=row["confronto"], metodo_rtk=row["metodo_rtk"],
                                memory=json.loads(row["memoria_json"] or "null"),
                                **{k: float(row[k]) if row[k] else None for k in fields}))
    fixes, imu, rays = [], [], []
    with gzip.open(src/full["sensors"], "rt", encoding="utf8") as f:
        if json.loads(next(f))["capture_id"] != full["sensor_id"]:
            raise ValueError("Sensori di altra prova")
        for line in f:
            frame = json.loads(line)
            if frame["event"] != "frame":
                break
            gps, orientation = frame["gps"], frame["imu"]
            if gps["valid"]:
                t = ms(gps["last_update"])
                if not fixes or t != fixes[-1]["t"]:
                    fixes.append(dict(t=t, xy=[gps["lat"], gps["lon"]], sat=gps["satellites"]))
            if orientation["valid"]:
                t = ms(orientation["last_update"])
                if not imu or t != imu[-1]["t"]:
                    imu.append(dict(t=t, heading=orientation["heading_deg"], roll=orientation["roll"],
                                    pitch=orientation["pitch"]))
            for packet in frame["lidar"]:
                rays.append([ms(packet["timestamp"]), packet["samples"]])
        if frame["event"] != "stop" or frame["lost"] or len(rays) != frame["packets"]:
            raise ValueError("Registro sensori incompleto")
    if telemetry_only:
        return dict(route=route, fixes=fixes, imu=imu, drive=drive, offsets=offsets)
    times = frames(mission.with_name(mission.stem+"-video.mkv"), cap["video"]["frames"])
    # Come lidar_live.snapshot, ultimo raggio per mezzo grado, inclusi i ritorni nulli.
    bins = {}
    scans = []
    j = 0
    for t in times:
        while j < len(rays) and rays[j][0] <= t:
            stamp, points = rays[j]
            for angle, distance, _ in points:
                bins[round(angle*2) % 720] = (stamp, angle, distance)
            j += 1
        scans.append([[a, d] for stamp, a, d in bins.values() if t-stamp <= 150 and d > 80])
    for seq in (fixes, imu, drive, offsets):
        if not seq or any(b["t"] < a["t"] for a, b in zip(seq, seq[1:])):
            raise ValueError("Sequenza temporale non valida")
    save("dati", dict(title=reference["mission"], origin=origin, block=BLOCK, times=times, drive=drive,
                      route=route, fixes=fixes, imu=imu, scans=scans, offsets=offsets))
    print(len(times), "fotogrammi,", len(fixes), "FIX,", len(imu), "IMU,", len(rays), "pacchetti LiDAR")


if __name__ == "__main__":
    prepare()
