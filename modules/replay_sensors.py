"""Registrazione dei sensori durante Riproduzione, senza accesso ai comandi."""
import asyncio
from collections import deque
import gzip
import json
import math
import shutil
import threading
import time

from modules.replay_recorder import recording_names
from modules.witmotion import MAX_AGE_S, compass_heading

PERIOD = .05
MIN_FREE = 256 * 1024**2


def encode(row):
    return (json.dumps(row, separators=(",", ":"), allow_nan=False)+"\n").encode()


def sensor_sample(reader, fields):
    try:
        data = reader()
        values = {k: data.get(k) for k in fields}
        for key, value in values.items():
            if isinstance(value, float) and not math.isfinite(value):
                values[key] = None
        return values
    except Exception as exc:
        return {"error": type(exc).__name__}


def age_ms(at, values):
    stamp = values.get("last_update")
    if type(stamp) not in (int, float) or stamp <= 0:
        return None
    return round((at-stamp)*1000, 3)


def frame(at, tick, gps, imu, packets, lost, error):
    gps["age_ms"] = age_ms(at, gps)
    imu["age_ms"] = age_ms(at, imu)
    if gps.get("rtk_status") in (None, "NO FIX"):
        # Il lettore GNSS può conservare le coordinate dell'ultimo FIX.
        gps["lat"] = gps["lon"] = None
    gps["valid"] = (gps.get("rtk_status") == "FIX" and gps["age_ms"] is not None
                    and 0 <= gps["age_ms"] <= 300 and gps.get("lat") is not None
                    and gps.get("lon") is not None)
    imu["valid"] = (imu["age_ms"] is not None and 0 <= imu["age_ms"] <= MAX_AGE_S*1000
                    and imu.get("heading_deg") is not None)
    lidar = []
    for seq, mono, stamp, samples in packets:
        # Differenza con segno. Il campione di posa può seguire il pacchetto.
        dg, di = age_ms(stamp, gps), age_ms(stamp, imu)
        paired = (gps["valid"] and imu["valid"] and abs(dg) <= 300 and abs(di) <= 100)
        lidar.append(dict(seq=seq, timestamp=stamp, monotonic=mono, gps_dt_ms=dg, imu_dt_ms=di,
                          paired=paired, samples=samples))
    return dict(event="frame", timestamp=at, monotonic=tick, gps=gps, imu=imu,
                lidar=lidar, lost=lost, lidar_error=error)


class SensorLog:
    def __init__(self, directory, started, capture_id, mission, readers, feed):
        self.directory = directory
        self.started = started
        self.capture_id = capture_id
        self.mission = mission
        self.gps, self.imu = readers
        self.headings = deque(maxlen=40)
        self.imu_updates = self.fix_updates = self.packets = self.lost = 0
        self.failed = False
        self.feed = feed
        self.cursor = feed.sequence
        self.last = None
        self.end = threading.Event()
        self.task = asyncio.create_task(asyncio.to_thread(self.run))

    def stop(self):
        self.last = self.feed.sequence
        self.end.set()

    def sample(self):
        cursor, packets, error = self.feed.raw_since(self.cursor)
        if self.last is not None:
            cursor = min(cursor, self.last)
            packets = [p for p in packets if p[0] <= cursor]
        lost = cursor-self.cursor-len(packets)
        self.cursor = cursor
        gps = sensor_sample(self.gps, ("last_update", "fix_utc_sod", "rtk_status", "lat", "lon",
                                       "alt", "satellites", "speed_kmh", "speed_update"))
        imu = sensor_sample(self.imu, ("last_update", "source", "roll", "pitch", "yaw", "heading_deg"))
        heading = compass_heading(imu, time.time()) if type(imu.get("last_update")) in (float, int) else None
        if heading is not None:
            self.headings.append((imu["last_update"], heading))
        return frame(time.time(), time.monotonic(), gps, imu, packets, lost, error)

    def run(self):
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            _, name = recording_names(self.started, self.capture_id)
            path = self.directory / name.replace(".json", ".sensori.jsonl.gz")
            if shutil.disk_usage(self.directory).free < MIN_FREE:
                raise OSError("Spazio residuo inferiore a 256 MiB")
            with path.open("xb") as file:
                print(f"[SENSORI] {path}", flush=True)
                self.write(file)
        except Exception as exc:
            self.failed = True
            print(f"[SENSORI] Registrazione interrotta ({type(exc).__name__}): {exc}", flush=True)

    def write(self, file):
        pending = [encode(dict(event="start", version=1, timestamp=self.started,
                               mission=self.mission, capture_id=self.capture_id))]
        count = lost = paired = 0
        previous_fix = previous_imu = None
        flush_at = time.monotonic()+1
        while True:
            tick = time.monotonic()
            row = self.sample()
            count += len(row["lidar"])
            paired += sum(p["paired"] for p in row["lidar"])
            lost += row["lost"]
            self.packets, self.lost = count, lost
            if row["gps"]["valid"] and row["gps"]["last_update"] != previous_fix:
                previous_fix = row["gps"]["last_update"]
                self.fix_updates += 1
            if row["imu"]["valid"] and row["imu"]["last_update"] != previous_imu:
                previous_imu = row["imu"]["last_update"]
                self.imu_updates += 1
            pending.append(encode(row))
            done = self.last is not None and self.cursor >= self.last
            if done:
                pending.append(encode(dict(event="stop", timestamp=time.time(), packets=count,
                                           paired=paired, lost=lost)))
            if done or tick >= flush_at or len(pending) >= 24:
                if shutil.disk_usage(self.directory).free < MIN_FREE:
                    raise OSError("Spazio residuo inferiore a 256 MiB")
                # Membri gzip indipendenti per limitare la perdita in caso di interruzione.
                with gzip.GzipFile(fileobj=file, mode="wb", compresslevel=1) as stream:
                    stream.writelines(pending)
                file.flush()
                if done:
                    return
                pending.clear()
                flush_at = tick+1
            self.end.wait(max(.001, PERIOD-(time.monotonic()-tick)))
