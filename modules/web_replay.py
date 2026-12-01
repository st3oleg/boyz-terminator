"""Supervised replay over the HP's existing control WebSocket."""

import asyncio
from contextlib import contextmanager, suppress
import json
import math
from pathlib import Path
import time
from uuid import uuid4

from modules.follow_route import (
    HOLD_TIMEOUT_S, PERIOD_S, READY_TIMEOUT_S,
    RouteStop, RoverFollower, angle_delta,
)
from modules.geofence_store import load_geofence
from modules.pure_pursuit import latlon_to_local_xy
from modules.route_replay import RouteReplay, _finite


PROTOCOL = "terminator-replay-v3"
WEB_ENTRY_RADIUS_M = 5.0
MEASURE_SECONDS = 10
CALIBRATION_SECONDS = 120


@contextmanager
def check(checks, name, success):
    try:
        yield
    except (RouteStop, AttributeError, KeyError, OSError, TypeError, ValueError, RecursionError) as exc:
        checks[name] = {"ok": False, "detail": str(exc)}
        raise
    checks[name] = {"ok": True, "detail": success}


def snapshot_valid(gps, imu, rtcm, now):
    return (gps["rtk_status"] == "FIX" and 0 <= now - gps["last_update"] <= 1.5
            and 0 <= now - imu["last_update"] <= 0.5
            and rtcm["connected"] and rtcm["age_seconds"] is not None
            and 0 <= rtcm["age_seconds"] <= 3)


def measured_heading(samples):
    if len(samples) < 5:
        raise ValueError("Campioni RTK FIX in avanti insufficienti")
    first, last = samples[0], samples[-1]
    points = [latlon_to_local_xy(sample["lat"], sample["lon"], first["lat"], first["lon"])
              for sample in samples]
    east, north = points[-1]
    length = math.hypot(east, north)
    if length < 1:
        raise ValueError("Spostamento insufficiente: serve almeno un metro")
    if any(abs(x * north - y * east) / length > 0.15 for x, y in points):
        raise ValueError("Spostamento non rettilineo: ripeti la misura")
    if any(abs(angle_delta(sample["imu_yaw_deg"] - last["imu_yaw_deg"])) > 8 for sample in samples):
        raise ValueError("Orientamento IMU variato durante la misura")
    course = math.degrees(math.atan2(north, east))
    return [(course, last["imu_yaw_deg"])], last


def build_follower(data, reference, profile_path, fence_path, checks=None):
    if checks is None:
        checks = {}
    with check(checks, "fence", "Perimetro selezionato uguale al geofence del Rover"):
        local_fence = verified_fence(data.get("geofence"), fence_path)
    with check(checks, "profile", "Profilo motori e margine di arresto verificati"):
        profile = json.loads(profile_path.read_text(encoding="utf-8-sig"))
        if not isinstance(profile, dict):
            raise ValueError("Profilo di guida non valido")
        clearance = _finite(profile.get("clearance_m"), "margine di arresto")
        if clearance < 0.75:
            raise ValueError("Margine di arresto inferiore al minimo del geofence")
    with check(checks, "mission", "Geometria compatibile con il margine del profilo"):
        route = build_route(data, local_fence, clearance)
    with check(checks, "profile", f"Profilo motori verificato · margine {clearance:g} m"):
        return RoverFollower(route, profile, approach_reference=reference, straight=True,
                             entry_radius=WEB_ENTRY_RADIUS_M, allow_loop=True, adaptive=True)


def build_route(data, local_fence, clearance):
    mission = data.get("mission")
    if (not isinstance(mission, dict) or not isinstance(mission.get("points"), list)
            or any(not isinstance(point, dict) for point in mission["points"])):
        raise ValueError("Missione non valida")
    return RouteReplay(mission, local_fence, margin_m=clearance)


def verified_fence(selected, fence_path):
    local_fence = load_geofence(fence_path.parent, fence_path.name)
    local_ring = RouteReplay._polygon(local_fence)[:-1]
    selected_ring = RouteReplay._polygon(selected)[:-1]
    # Accept a different starting vertex or winding for the same perimeter.
    if len(local_ring) != len(selected_ring) or local_ring[0] not in selected_ring:
        raise ValueError("Il geofence selezionato non coincide con quello abilitato a bordo")
    index = selected_ring.index(local_ring[0])
    selected_ring = selected_ring[index:] + selected_ring[:index]
    if local_ring != selected_ring and local_ring != selected_ring[:1] + selected_ring[:0:-1]:
        raise ValueError("Il geofence selezionato non coincide con quello abilitato a bordo")

    return local_fence


class ReplaySession:
    def __init__(self, socket):
        self.socket = socket
        self.started_measurement = None
        self.samples = []
        self.reference = None
        self.measurement_task = None
        self.challenge = None
        self.last_hold = None
        self.stop_reason = None
        self.task = None
        self.checks = {}

    async def status(self, state, detail, **extra):
        await asyncio.wait_for(self.socket.send_json({
            "type": "replay_control", "state": state, "detail": detail, **extra,
        }), timeout=0.25)

    def accept_hold(self, challenge, now):
        if self.challenge is None or self.stop_reason is not None:
            return
        token, issued = self.challenge
        if challenge == token and 0 <= now - issued <= HOLD_TIMEOUT_S / 2:
            self.last_hold = issued
            self.challenge = None


class WebReplay:
    def __init__(self, snapshot, motion_state, drive, neutral, *, profile_path, fence_path):
        self.snapshot = snapshot
        self.motion_state = motion_state
        self.drive = drive
        self.neutral = neutral
        self.profile_path = Path(profile_path)
        self.fence_path = Path(fence_path)
        self.owner = None
        self.sessions = set()
        self.stop_generation = 0

    def stop(self, reason):
        self.stop_generation += 1
        if self.owner is not None and self.owner.stop_reason is None:
            self.owner.stop_reason = reason
            self.neutral()
        return self.owner is not None

    def sample(self, gps, imu, rtcm, now):
        if not self.sessions:
            return
        left, right, available = self.motion_state()
        tick = time.monotonic()
        for session in self.sessions:
            start = session.started_measurement
            if start is None or tick - start > MEASURE_SECONDS + PERIOD_S:
                continue
            if (self.owner is not None or not available or left < 0 or right < 0
                    or not snapshot_valid(gps, imu, rtcm, now)):
                session.started_measurement = None
                session.samples.clear()
                continue
            if left <= 0 or right <= 0 or gps["last_update"] < now - (tick - start):
                continue
            if session.samples and gps["last_update"] <= session.samples[-1]["fix_timestamp"]:
                continue
            session.samples.append({
                "lat": gps["lat"], "lon": gps["lon"], "fix_timestamp": gps["last_update"],
                "imu_yaw_deg": imu["yaw"],
            })

    def align(self, follower, checks):
        left, right, available = self.motion_state()
        gps, imu, rtcm, now = self.snapshot()
        sensors = (
            ("rtk", gps["rtk_status"] == "FIX" and 0 <= now - gps["last_update"] <= 1.5, "RTK FIX attuale"),
            ("rtcm", rtcm["connected"] and rtcm["age_seconds"] is not None
             and 0 <= rtcm["age_seconds"] <= 3, "Correzioni RTCM attuali"),
            ("imu", 0 <= now - imu["last_update"] <= 0.5, "IMU attuale"),
        )
        for name, valid, detail in sensors:
            checks[name] = {"ok": valid, "detail": detail if valid else f"Serve {detail}"}
        missing = [checks[name]["detail"] for name, valid, _ in sensors if not valid]
        if missing:
            raise RouteStop(". ".join(missing))

        with check(checks, "position", "Rover fermo e posizione confermata"):
            if not available or left or right:
                raise RouteStop("Ferma il Rover e verifica che la trazione reale sia disponibile")
            anchor = follower.approach_reference[1]
            remaining = CALIBRATION_SECONDS - (now - anchor["fix_timestamp"])
            if not 0 <= remaining <= CALIBRATION_SECONDS:
                checks["orientation"] = {"ok": False, "detail": "Calibrazione scaduta"}
                raise RouteStop("Calibrazione scaduta. Ripeti la misura")
            drift, turn = follower.reference_pose_delta(gps, imu)
            if drift > 0.5 or turn > 8:
                checks["orientation"] = {"ok": False, "detail": "Posa cambiata dopo la misura"}
                raise RouteStop(f"Posa cambiata dopo la misura ({drift:.2f} m, {turn:.1f}°). Ripeti la misura")
        checks["orientation"] = {"ok": True, "detail": "Orientamento GNSS e IMU validi"}
        with check(checks, "alignment", "Raccordo o ingresso in traccia verificato"):
            guidance = follower.align(gps, imu, rtcm, now)
        return guidance, gps, remaining

    async def confirm_stopped_pose(self, offsets, moving, socket):
        deadline = time.monotonic() + 25
        stopped_since = None
        previous = None
        while time.monotonic() < deadline:
            if socket.closed:
                raise RouteStop("Connessione chiusa durante la misura")
            gps, imu, rtcm, now = self.snapshot()
            left, right, available = self.motion_state()
            if self.owner is not None or not available or left < 0 or right < 0:
                raise RouteStop("Arresta la trazione manuale e ripeti la misura in avanti")
            if left or right or not snapshot_valid(gps, imu, rtcm, now):
                stopped_since = previous = None
            else:
                if stopped_since is None:
                    stopped_since = now
                stamp = gps["last_update"]
                if stamp >= stopped_since and (previous is None or stamp > previous["last_update"]):
                    if previous is not None and math.hypot(*latlon_to_local_xy(
                            gps["lat"], gps["lon"], previous["lat"], previous["lon"])) <= 0.15:
                        east, north = latlon_to_local_xy(gps["lat"], gps["lon"], moving["lat"], moving["lon"])
                        angle = math.radians(offsets[0][0])
                        lateral = abs(-east * math.sin(angle) + north * math.cos(angle))
                        forward = east * math.cos(angle) + north * math.sin(angle)
                        turn = abs(angle_delta(imu["yaw"] - moving["imu_yaw_deg"]))
                        if lateral > 0.30 or not -0.2 <= forward <= 2 or turn > 8:
                            raise RouteStop(f"Rover spostato o ruotato mentre si fermava ({forward:.2f} m avanti, "
                                            f"{lateral:.2f} m di lato, {turn:.1f}°). Ripeti la misura")
                        return {**gps, "fix_timestamp": stamp, "imu_yaw_deg": imu["yaw"]}
                    previous = gps
            await asyncio.sleep(PERIOD_S)
        raise RouteStop("Posa ferma non confermata: servono due FIX consecutivi con i motori a zero")

    async def finish_measurement(self, session):
        try:
            offsets, moving = measured_heading(session.samples)
            await session.status("settling", "Ferma il Rover. Attendo due nuovi FIX a motori fermi")
            anchor = await self.confirm_stopped_pose(offsets, moving, session.socket)
            session.reference = (offsets, anchor)
            await session.status("measured", "Orientamento acquisito a bordo", calibration={
                "heading_deg": (90 - offsets[0][0]) % 360,
                "lat": anchor["lat"], "lon": anchor["lon"],
                "fix_timestamp": anchor["fix_timestamp"],
            })
        except (RouteStop, KeyError, TypeError, ValueError) as exc:
            if not session.socket.closed:
                await session.status("blocked", str(exc))
        except (ConnectionError, asyncio.TimeoutError):
            await session.socket.close()

    async def prepare(self, session, data):
        if self.owner is not None:
            raise RouteStop("È già in corso una riproduzione")
        with check(session.checks, "orientation", "Orientamento acquisito a bordo"):
            if session.reference is None:
                raise RouteStop("Misura prima l’orientamento GNSS")
        generation = self.stop_generation
        follower = await asyncio.to_thread(build_follower, data, session.reference,
                                           self.profile_path, self.fence_path, session.checks)
        if self.owner is not None or generation != self.stop_generation:
            raise RouteStop("Preparazione interrotta. Avvia una nuova validazione")
        run_seconds = follower.run_seconds
        guidance, gps, remaining = self.align(follower, session.checks)
        approach = None
        if follower.approaching:
            route = follower.mission_route
            approach = [[gps["lat"], gps["lon"]], [route.origin_lat, route.origin_lon]]
        validation = {"points_count": len(follower.mission_route.path),
                      "length_m": round(follower.mission_route.length_m, 2), "loop": follower.loop,
                      "entry_radius_m": follower.entry_radius, "approach": approach, "guidance": guidance,
                      "remaining_seconds": remaining}
        self.owner = session
        session.stop_reason = session.last_hold = session.challenge = None
        session.task = asyncio.create_task(self.run(session, follower, run_seconds, validation))

    async def run(self, session, follower, run_seconds, validation=None):
        validity = validation["remaining_seconds"] if validation else READY_TIMEOUT_S
        deadline = time.monotonic() + min(READY_TIMEOUT_S, validity)
        last_step = None
        reason = "Calibrazione scaduta. Ripeti la misura" if validation else "Attesa avvio scaduta"
        try:
            await session.status("ready", "Pronto. Premi Avvia riproduzione",
                                 checks=session.checks, validation=validation)
            while time.monotonic() < deadline:
                if session.stop_reason or session.socket.closed:
                    raise RouteStop(session.stop_reason or "Connessione chiusa")
                now = time.monotonic()
                if session.challenge is None or now - session.challenge[1] > HOLD_TIMEOUT_S / 2:
                    session.challenge = (uuid4().hex, now)
                    await session.status("presence", "", challenge=session.challenge[0])
                if session.stop_reason or session.socket.closed:
                    raise RouteStop(session.stop_reason or "Connessione chiusa")
                tick = time.monotonic()
                if session.last_hold is not None:
                    if tick - session.last_hold > HOLD_TIMEOUT_S:
                        raise RouteStop("Comando di presenza operatore scaduto")
                    if last_step is None:
                        # Replan on the first hold against the actual starting pose.
                        follower.route = follower.mission_route
                        follower.approaching = False
                        follower.run_seconds = run_seconds
                        self.align(follower, session.checks)
                        await session.status("running", "Riproduzione in corso")
                        if session.stop_reason or time.monotonic() - session.last_hold > HOLD_TIMEOUT_S:
                            raise RouteStop(session.stop_reason or "Comando di presenza operatore scaduto")
                        tick = time.monotonic()
                        last_step = tick - PERIOD_S
                        deadline = tick + follower.run_seconds
                        reason = "Tempo massimo della prova raggiunto"
                    command, _ = follower.step(*self.snapshot(), tick, tick - last_step)
                    self.drive(*command)
                    last_step = tick
                await asyncio.sleep(PERIOD_S)
            if last_step is None and validation:
                session.checks["orientation"] = {"ok": False, "detail": "Calibrazione scaduta"}
        except (RouteStop, ValueError) as exc:
            reason = str(exc)
        except (ConnectionError, asyncio.TimeoutError):
            reason = "Connessione con l’operatore interrotta"
        except Exception as exc:
            reason = "Errore nel controllo della trazione"
            print(f"[REPLAY] {type(exc).__name__}: {exc}")
        finally:
            try:
                self.neutral()
            finally:
                self.owner = None
        print(f"[REPLAY] Arresto: {reason}", flush=True)
        if not session.socket.closed:
            with suppress(ConnectionError, asyncio.TimeoutError):
                await session.status("stopped", reason, checks=session.checks)

    async def handle(self, request):
        from aiohttp import web

        ws = web.WebSocketResponse(protocols=(PROTOCOL,), max_msg_size=5_200_000, heartbeat=10)
        await ws.prepare(request)
        session = ReplaySession(ws)
        self.sessions.add(session)
        try:
            async for message in ws:
                if message.type != web.WSMsgType.TEXT:
                    continue
                try:
                    data = json.loads(message.data)
                    action = data.get("type")
                    if action == "stop":
                        if self.owner is session:
                            self.stop("Arresto operatore")
                    elif action == "hold":
                        if self.owner is session:
                            session.accept_hold(data.get("challenge"), time.monotonic())
                    elif self.owner is session:
                        continue
                    elif session.measurement_task is not None and not session.measurement_task.done():
                        continue
                    elif action == "measure":
                        session.reference = None
                        if self.owner is not None:
                            raise RouteStop("È già in corso una riproduzione")
                        if not self.motion_state()[2]:
                            raise RouteStop("Verifica che la trazione reale sia disponibile e termina la registrazione")
                        session.samples.clear()
                        session.started_measurement = time.monotonic()
                        await session.status("measuring", "Guida in avanti in rettilineo")
                    elif action == "measure_finish":
                        start = session.started_measurement
                        session.started_measurement = None
                        if start is None or not MEASURE_SECONDS <= time.monotonic() - start <= 15:
                            raise RouteStop("Misura incompleta. Verifica FIX, RTCM, IMU e guida in avanti")
                        session.measurement_task = asyncio.create_task(self.finish_measurement(session))
                    elif action == "prepare":
                        session.checks = {}
                        await self.prepare(session, data)
                except (RouteStop, AttributeError, KeyError, OSError, TypeError, ValueError, RecursionError) as exc:
                    await session.status("blocked", str(exc), checks=session.checks if action == "prepare" else {})
        finally:
            self.sessions.discard(session)
            if session.measurement_task is not None:
                session.measurement_task.cancel()
                await asyncio.gather(session.measurement_task, return_exceptions=True)
            if self.owner is session:
                self.stop("Connessione con l’operatore chiusa")
            if session.task is not None:
                await session.task
        return ws
