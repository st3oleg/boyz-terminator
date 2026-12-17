"""CSV degli scarti di una singola Riproduzione, indipendente da video e telemetro."""
import asyncio
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
import shutil
import time
from uuid import uuid4

from modules.lidar_lane import estimate_lane
from modules.lane_memory import memory_view
from modules.lidar_live import lidar
from modules.replay_recorder import recording_names
from modules.replay_sensors import SensorLog


HEADER = ("campione_utc", "sx_m", "dx_m", "larghezza_m", "scarto_dx_m", "prua_dx_gradi",
          "supporto", "qualita_min", "rtk_dx_m", "lidar_meno_rtk_m", "eta_fix_ms",
          "progressiva_m", "confronto", "eta_lidar_ms", "traccia", "memoria_json")
PERIOD = .2


def offset_row(at, scan, rtk, mission, lane=None, memory=None):
    if lane is None:
        lane = estimate_lane(scan)
    delta = None
    status = rtk.get("error")
    if not status:
        if lane.get("error"):
            status = "Corsia non disponibile"
        elif abs(lane["angle"]-rtk["angle_deg"]) > 10:
            status = "Direzioni divergenti oltre 10°"
        else:
            delta = round(lane["offset"]-rtk["offset_m"], 4)
    return [datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="milliseconds"),
            *(round(lane[k], 4) if k in lane else None for k in ("left", "right", "width", "offset", "angle")),
            lane.get("error") or lane["quality"], 0, rtk.get("offset_m"), delta, rtk.get("fix_age_ms"),
            rtk.get("progress_m"), status or "OK", scan.get("age_ms"), mission,
            json.dumps(memory, separators=(",", ":"), allow_nan=False)]


class OffsetLog:
    def __init__(self, directory, session, read_rtk, started, sensor_readers=None):
        self.directory = Path(directory)
        self.session = session
        self.read_rtk = read_rtk
        self.started = started
        self.sensor_readers = sensor_readers
        self.capture_id = uuid4().hex[:12]
        source = (session.replay_input or {}).get("mission") or {}
        self.mission = str(source.get("mission") or "Traccia").strip()[:100]
        self.sensors = (SensorLog(self.directory, started, self.capture_id, self.mission,
                                  sensor_readers, lidar) if sensor_readers else None)
        if self.mission.startswith(("=", "+", "-", "@")):
            self.mission = "'" + self.mission
        self.count = 0
        self.latest = None
        self.end = asyncio.Event()
        self.task = asyncio.create_task(self.record())

    def stop(self):
        self.end.set()
        if self.sensors:
            self.sensors.stop()

    async def finish(self):
        tasks = {self.task}
        if self.sensors:
            tasks.add(self.sensors.task)
        await asyncio.wait(tasks, timeout=1)

    def append(self, at, scan, rtk):
        lane = estimate_lane(scan)
        memory = memory_view(self.sensor_readers, scan, lane) if self.sensor_readers else None
        row = offset_row(at, scan, rtk, self.mission, lane, memory)
        if not self.count:
            _, name = recording_names(self.started, self.capture_id)
            self.path = self.directory / Path(name).with_suffix(".csv")
            self.directory.mkdir(parents=True, exist_ok=True)
        if self.count % 25 == 0 and shutil.disk_usage(self.directory).free < 256*1024**2:
            raise OSError("Spazio residuo inferiore a 256 MiB")
        with self.path.open("a" if self.count else "x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            if not self.count:
                writer.writerow(HEADER)
                print(f"[SCARTI] {self.path}", flush=True)
            writer.writerow(row)
        self.count += 1
        return dict(zip(HEADER, row))

    async def record(self):
        try:
            while not self.end.is_set():
                tick = time.monotonic()
                try:
                    scan = lidar.snapshot()
                except Exception as exc:
                    scan = {"error": f"LiDAR indisponibile ({type(exc).__name__})"}
                at = time.time()
                rtk = self.read_rtk(self.session, at)
                # Una sola operazione in volo. Nessun recupero di campioni persi.
                self.latest = (at, await asyncio.to_thread(self.append, at, scan, rtk))
                delay = max(.01, PERIOD-(time.monotonic()-tick))
                try:
                    await asyncio.wait_for(self.end.wait(), delay)
                except asyncio.TimeoutError:
                    pass
        except Exception as exc:
            print(f"[SCARTI] Registrazione interrotta ({type(exc).__name__}): {exc}", flush=True)
