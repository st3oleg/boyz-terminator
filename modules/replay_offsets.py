"""CSV degli scarti di una singola Riproduzione, indipendente da video e telemetro."""
import asyncio
import csv
import json
from statistics import median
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
          "progressiva_m", "confronto", "eta_lidar_ms", "traccia", "memoria_json",
          "metodo_rtk", "ritardo_scansione_ms", "dt_imu_ms", "intervallo_fix_ms")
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
            json.dumps(memory, separators=(",", ":"), allow_nan=False),
            "diretto" if "offset_m" in rtk else None, None, None, None]


def interpolate(row, scan_time, first, last, headings):
    """Interpolate signed deviations between two nearby projections on the route."""
    span = last["fix"] - first["fix"]
    advance = last["progress_m"] - first["progress_m"]
    turn = (last["bearing"] - first["bearing"] + 180) % 360 - 180
    if not (0 < span <= 1.25 and first["fix"] < scan_time < last["fix"]
            and 0 <= advance <= 1.5 and abs(turn) <= 10):
        row["confronto"] = "Intervallo RTK incompatibile"
        return
    row["intervallo_fix_ms"] = round(span*1000)
    if not headings:
        row["confronto"] = "Prua IMU assente"
        return
    stamp, heading = min(headings, key=lambda pair: abs(scan_time-pair[0]))
    dt = scan_time - stamp
    row["dt_imu_ms"] = round(dt*1000)
    if abs(dt) > .100:
        row["confronto"] = "IMU oltre 100 ms"
        return
    fraction = (scan_time - first["fix"]) / span
    angle = (heading - first["bearing"] - fraction*turn + 180) % 360 - 180
    if abs(angle) > 35 or abs(row["prua_dx_gradi"] - angle) > 10:
        row["confronto"] = "Direzioni incompatibili"
        return
    offset = first["offset_m"] + fraction*(last["offset_m"] - first["offset_m"])
    row.update(rtk_dx_m=round(offset, 4), lidar_meno_rtk_m=round(row["scarto_dx_m"]-offset, 4),
               progressiva_m=round(first["progress_m"]+fraction*advance, 2),
               confronto="OK interpolato", metodo_rtk="interpolato")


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
        self.failed = False
        self.latest = None
        self.anchor = None
        self.pending = []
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

    def measure(self, at, scan, rtk):
        lane = estimate_lane(scan)
        memory = memory_view(self.sensor_readers, scan, lane) if self.sensor_readers else None
        row = dict(zip(HEADER, offset_row(at, scan, rtk, self.mission, lane, memory)))
        if not lane.get("error"):
            row["ritardo_scansione_ms"] = median(p[3] for p in scan["points"] if 0 <= p[3] <= 150)
        return row

    def flush_pending(self, last=None):
        rows = []
        headings = self.sensors.headings.copy() if self.sensors else ()
        for stamp, row in self.pending:
            row.pop("sync_pending", None)
            if last and row["scarto_dx_m"] is not None:
                interpolate(row, stamp, self.anchor, last, headings)
            rows.append(row)
        self.pending.clear()
        return rows

    def collect(self, at, row, rtk):
        # A pause, invalid FIX or manoeuvre breaks the interpolation interval.
        if (self.anchor and rtk.get("wait_for_fix") == self.anchor["fix"]
                and 0 < at-self.anchor["fix"] <= 1.25 and len(self.pending) < 7):
            row["sync_pending"] = True
            self.pending.append((at-(row["ritardo_scansione_ms"] or 0)/1000, row))
            return []
        last = rtk if "fix" in rtk else None
        rows = self.flush_pending(last)
        self.anchor = last
        return rows + [row]

    def append(self, rows):
        if not self.count:
            _, name = recording_names(self.started, self.capture_id)
            self.path = self.directory / Path(name).with_suffix(".csv")
            self.directory.mkdir(parents=True, exist_ok=True)
        check_space = not self.count or self.count//25 != (self.count+len(rows))//25
        if check_space and shutil.disk_usage(self.directory).free < 256*1024**2:
            raise OSError("Spazio residuo inferiore a 256 MiB")
        with self.path.open("a" if self.count else "x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, HEADER)
            if not self.count:
                writer.writeheader()
                print(f"[SCARTI] {self.path}", flush=True)
            writer.writerows(rows)
        self.count += len(rows)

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
                row = await asyncio.to_thread(self.measure, at, scan, rtk)
                rows = self.collect(at, row, rtk)
                self.latest = (at, row)
                if rows:
                    await asyncio.to_thread(self.append, rows)
                delay = max(.01, PERIOD-(time.monotonic()-tick))
                try:
                    await asyncio.wait_for(self.end.wait(), delay)
                except asyncio.TimeoutError:
                    pass
            if self.pending:
                await asyncio.to_thread(self.append, self.flush_pending())
        except Exception as exc:
            self.failed = True
            self.flush_pending()
            print(f"[SCARTI] Registrazione interrotta ({type(exc).__name__}): {exc}", flush=True)
