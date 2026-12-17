"""Short-lived, display-only vineyard geometry in local east/north metres."""
from collections import deque
from math import cos, dist, radians, sin
from threading import Lock
import time

from modules.lidar_lane import estimate_lane
from modules.pure_pursuit import latlon_to_local_xy
from modules.witmotion import compass_heading


TTL = 120
LIDAR_AHEAD_OF_ANTENNA_M = 0.43


def world(origin, heading, x, y):
    a = radians(heading)
    return (origin[0]+x*cos(a)+y*sin(a), origin[1]-x*sin(a)+y*cos(a))


def local(origin, heading, point):
    return world((0, 0), -heading, point[0]-origin[0], point[1]-origin[1])


def angle(a, b):
    return abs((a-b+180) % 360-180)


def segments(pos, direction, lane):
    return tuple(tuple(world(pos, direction, x, y) for y in span)
                 for x, span in zip((-lane["left"], lane["right"]), lane["spans"]))


class LaneMemory:
    def __init__(self):
        self.lock = Lock()
        self.origin = None
        self.history = deque(maxlen=32)
        self.ends = deque(maxlen=8)
        self.previous = None
        self.last = None
        self.turning = False
        self.reset_track()

    def reset_track(self):
        self.direction = None
        self.pending = []
        self.seen_ahead = False
        self.candidate = None
        self.farthest = None
        self.start = None
        self.anchor = None

    def close_track(self, now):
        if self.candidate and now-self.candidate[0] <= 8 and self.candidate[2] >= 3:
            self.ends.append((now, self.candidate[1]))
        self.turning = True
        self.reset_track()

    def update(self, now, pos, heading, lane):
        # A turn alone never creates endpoints. They need repeated bilateral evidence.
        if self.direction is not None:
            if self.candidate and now-self.candidate[0] > 8:
                self.candidate = None
            beyond = (self.candidate and self.candidate[2] >= 3 and
                      all(local(pos, self.direction, p)[1] < -.5 for p in self.candidate[1]))
            if angle(heading, self.direction) >= 25 or beyond:
                self.close_track(now)
                return
        if lane.get("error"):
            self.pending.clear()
            return
        direction = (heading-lane["angle"]) % 360
        sides = segments(pos, direction, lane)
        tips = tuple(side[1] for side in sides)
        if self.direction is None:
            if lane["quality"] != "buono" or abs(lane["angle"]) > 15:
                self.pending.clear()
                return
            if self.pending and (angle(direction, self.pending[0][0]) > 6 or
                                 angle(heading, self.pending[0][1]) > 8 or
                                 abs(lane["offset"]-self.pending[0][2]) > .35):
                self.pending.clear()
            self.pending.append((direction, heading, lane["offset"], now))
            if len(self.pending) < 3 or now-self.pending[0][3] < .35:
                return
            self.start = pos
            self.turning = False
        elif angle(direction, self.direction) > 10:
            return
        self.direction = direction
        ahead = [s[1] for s in lane["spans"]]
        if min(ahead) >= 2.5:
            self.seen_ahead = True
        if self.farthest is None:
            self.farthest = tips
        else:
            self.farthest = tuple(max(pair, key=lambda p: local(pos, direction, p)[1])
                                  for pair in zip(self.farthest, tips))
        # Absence of returns beyond a gap is insufficient if we already saw a continuation.
        near = (self.seen_ahead and local(self.start, direction, pos)[1] >= 1
                and max(ahead) <= 1.8 and abs(ahead[0]-ahead[1]) <= 1.2
                and all(dist(a, b) < .6 for a, b in zip(self.farthest, tips)))
        if near:
            count = 1
            if self.candidate and now-self.candidate[0] < 1.5 and all(
                    dist(a, b) < .55 for a, b in zip(self.candidate[1], tips)):
                count += self.candidate[2]
            self.candidate = (now, tips, count)
        else:
            self.candidate = None
        if lane["quality"] == "buono" or near:
            # Keep the first position of the bin, even for many small movements.
            if self.anchor is not None and dist(pos, self.anchor) < 2:
                self.history.pop()
            else:
                self.anchor = pos
            self.history.append((now, self.anchor, sides))

    def observe(self, gps, imu, lane, now):
        with self.lock:
            if self.last is not None and (now < self.last-1 or now-self.last > TTL):
                self.history.clear()
                self.ends.clear()
                self.origin = self.previous = None
                self.turning = False
                self.reset_track()
                self.last = None
            fix = gps.get("last_update") or 0
            heading = compass_heading(imu, now)
            if (gps.get("rtk_status") != "FIX" or not 0 <= now-fix <= 1.5
                    or gps.get("lat") is None or gps.get("lon") is None):
                return {"error": "Memoria sospesa · serve FIX RTK recente"}
            if heading is None:
                return {"error": "Memoria sospesa · serve prua IMU calibrata"}
            coords = gps["lat"], gps["lon"]
            if self.origin is None:
                self.origin = coords
            antenna = latlon_to_local_xy(*coords, *self.origin)
            # Use the sensor centre for both storing and reprojecting scans.
            pos = world(antenna, heading, 0, LIDAR_AHEAD_OF_ANTENNA_M)
            if self.last is None or now-self.last >= .14:
                if self.last is not None and now-self.last > 3:
                    self.reset_track()
                    self.turning = False
                if self.previous and dist(pos, self.previous) > 4:
                    self.reset_track()
                    self.history.clear()
                    self.ends.clear()
                    self.turning = False
                self.update(now, pos, heading, lane)
                self.previous, self.last = pos, now
            lines, markers = [], []
            for stamp, anchor, sides in self.history:
                if now-stamp <= TTL and dist(anchor, pos) <= 22:
                    lines.extend([[local(pos, heading, p) for p in side] for side in sides])
            for stamp, tips in self.ends:
                if now-stamp <= TTL:
                    markers.extend(local(pos, heading, p) for p in tips if dist(pos, p) <= 16)
            return dict(lines=lines, ends=markers, turning=self.turning,
                        approach=bool(self.candidate and self.candidate[2] >= 3),
                        fix_ms=round((now-fix)*1000))


memory = LaneMemory()


def memory_view(readers, scan, lane=None):
    try:
        gps, imu = (reader() for reader in readers)
        now = time.time()
        return memory.observe(gps, imu, lane if lane is not None else estimate_lane(scan), now)
    except Exception as exc:
        # A failed overlay must not interrupt the CSV or the live range finder.
        return {"error": f"Memoria non disponibile ({type(exc).__name__})"}
