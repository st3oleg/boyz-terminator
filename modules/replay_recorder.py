"""Registrazione passiva per una corsa, senza accesso ai comandi di guida."""
import asyncio
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import shutil
from uuid import uuid4

from modules.filare_recording import FilareRecording
from modules.mission_archive import mission_body, save_local_mission
from modules.replay_log import ReplayLog


def recording_names(started_at, capture_id):
    try:
        zone = ZoneInfo("Europe/Rome")
    except ZoneInfoNotFoundError:
        # Keep saving with the system clock on hosts without IANA zone data.
        zone = None
    start = datetime.fromtimestamp(started_at, zone)
    return (f"Riproduzione {start:%Y-%m-%d %H:%M:%S}",
            f"Riproduzione_{start:%Y-%m-%d_%H-%M-%S}_{capture_id}.json")


class ReplayRecorder:
    def __init__(self, directory, available):
        self.directory = Path(directory)
        self.available = available
        self.task = None
        self.owner = None

    @property
    def busy(self):
        return self.task is not None and not self.task.done()

    async def notify(self, session, phase, detail):
        if not session.socket.closed:
            with suppress(ConnectionError, OSError, RuntimeError, asyncio.TimeoutError):
                await session.status("capture_status", detail, capture_phase=phase)

    def start(self, session):
        if self.busy or not self.available():
            asyncio.create_task(self.notify(session, "error", "Registratore occupato. Corsa senza allegati."))
            return
        self.owner = session
        self.points = []
        self.reason = ""
        self.end = asyncio.Event()
        source = (session.replay_input or {}).get("mission") or {}
        self.source = str(source.get("mission") or "Traccia")[:64]
        self.offsets = session.capture_offsets if session.record_full else None
        self.drive = None
        self.early = []
        self.samples = 0
        self.task = asyncio.create_task(self.record(session))

    def sample(self, session, sample, rtcm):
        if self.owner is not session or self.end.is_set():
            return
        if self.offsets:
            # Keep the UTC key only. The CSV may still be waiting for the next FIX.
            drive = dict(sample["drive"])
            stamp = (drive.pop("offsets", None) or {}).get("campione_utc")
            rtcm = rtcm or {}
            row = dict(sample, drive=drive, campione_utc=stamp,
                       rtcm_connected=rtcm.get("connected"), rtcm_age_s=rtcm.get("age_seconds"))
            if self.drive:
                self.drive.sample("sample", **row)
            elif len(self.early) < 32:
                self.early.append(row)
            else:
                self.stop(session, "Avvio registro guida troppo lento")
                return
            self.samples += 1
        if not sample["fix_valid"]:
            return
        if self.points and sample["fix_timestamp"] <= self.points[-1]["fix_timestamp"]:
            return
        # Margine sotto il limite di 5 MB dell'archivio. Una sola misura per FIX.
        if len(self.points) >= 10000:
            self.stop(session, "Limite di 10.000 FIX raggiunto")
            return
        point = {k: sample[k] for k in ("timestamp", "fix_timestamp", "lat", "lon", "heading_deg", "rtk_status")}
        point["sample_index"] = len(self.points) + 1
        self.points.append(point)

    def stop(self, session, reason=""):
        if self.owner is session and not self.end.is_set():
            self.reason = reason
            self.end.set()

    async def shutdown(self):
        if self.busy:
            self.stop(self.owner)
            await asyncio.shield(self.task)

    def free_space(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(self.directory).free >= 256 * 1024**2

    def full_warnings(self):
        sensors = self.offsets.sensors
        return [message for failed, message in (
            (self.drive.failed or self.drive.dropped or not self.samples, "Registro guida incompleto"),
            (self.offsets.failed or not self.offsets.count, "CSV scostamenti non disponibile"),
            (sensors.failed or sensors.lost or not sensors.packets, "Registro sensori incompleto"),
            (not sensors.fix_updates, "Attesa FIX RTK"),
            (not sensors.imu_updates, "Attesa IMU calibrata"),
        ) if failed]

    async def record(self, session):
        try:
            if not await asyncio.to_thread(self.free_space):
                await self.notify(session, "error", "Spazio insufficiente sul Rover. Registrazione non avviata.")
                return
            if self.end.is_set():
                await self.notify(session, "error", "Corsa terminata prima della registrazione.")
                return
            if session.record_full and (not self.offsets or not self.offsets.sensors):
                await self.notify(session, "error", "Registro sensori non disponibile sul Rover")
                return
            capture = FilareRecording(self.directory, uuid4().hex, "usb1", True)
            if self.offsets:
                sensors = self.offsets.sensors
                _, filename = recording_names(self.offsets.started, self.offsets.capture_id)
                base = Path(filename).stem
                inputs = session.replay_input or {}
                self.drive = ReplayLog(capture.directory, capture_id=capture.session_id,
                                       sensor_id=self.offsets.capture_id, reference=inputs.get("mission"),
                                       parameters=inputs.get("parameters"))
                for row in self.early:
                    self.drive.sample("sample", **row)
                self.early.clear()
            try:
                capture.start()
                while not self.end.is_set():
                    state = capture.status()
                    errors = [state[k] for k in ("video_error", "lidar_error") if state[k]]
                    detail = (f"{len(self.points)} FIX · {state['video_frames']} frame · "
                              f"{state['lidar_packets']} pacchetti LiDAR")
                    if self.drive:
                        detail += (f" · {sensors.imu_updates} IMU · {self.samples} guida"
                                   f" · {self.offsets.count} righe CSV")
                        errors.extend(self.full_warnings())
                    await self.notify(session, "partial" if errors else "active",
                                      " · ".join([detail, *errors]))
                    try:
                        await asyncio.wait_for(self.end.wait(), 1)
                    except asyncio.TimeoutError:
                        if not await asyncio.to_thread(self.free_space):
                            self.stop(session, "Spazio residuo insufficiente")
            finally:
                self.end.set()
                if self.drive:
                    self.drive.finish(samples=self.samples, reason=self.reason or session.stop_reason)
                metadata = await capture.finish()
                if self.drive:
                    await self.drive.task
            timestamp = metadata["started_at"]
            title, name = recording_names(timestamp, metadata["id"])
            mission = dict(schema_version=3, mission=title, source_mission=self.source,
                           timestamp=timestamp, points_count=len(self.points), points=self.points,
                           sampling="one sample per distinct valid replay FIX", capture=metadata,
                           capture_warning=self.reason)
            warnings = [self.reason] if self.reason else []
            if self.drive:
                if self.offsets.end.is_set():
                    await self.offsets.finish()
                    if not self.offsets.task.done() or not sensors.task.done():
                        warnings.append("File sensori in chiusura")
                warnings.extend(self.full_warnings())
                mission["full_recording"] = dict(
                    drive=self.drive.path.name, samples=self.samples, dropped=self.drive.dropped,
                    sensor_id=self.offsets.capture_id, offsets=base+".csv", sensors=base+".sensori.jsonl.gz",
                    imu_updates=sensors.imu_updates, fix_updates=sensors.fix_updates,
                    lidar_packets=sensors.packets, lost=sensors.lost)
            if not self.points:
                warnings.append("Nessun FIX")
            for key in ("video", "lidar"):
                stream = metadata[key]
                if stream["error"] or not stream["saved"]:
                    warnings.append(stream["error"] or f"{key} assente")
            result = "Parziale" if warnings else "Salvata"
            if self.drive:
                mission["capture_warning"] = " · ".join(warnings)
                result += " · tutti i dati" if not warnings else " · verifica i sensori"
            await asyncio.to_thread(self.save, name, mission)
            await self.notify(session, "warning" if warnings else "saved",
                              " · ".join([f"{result} sul Rover: {title}", *warnings]))
        except Exception as exc:
            print(f"[REPLAY REC] {type(exc).__name__}: {exc}", flush=True)
            await self.notify(session, "error", "Registrazione non completata. Verifica i file sul Rover.")
        finally:
            self.owner = None

    def save(self, name, mission):
        save_local_mission(self.directory, name, mission_body(mission))
