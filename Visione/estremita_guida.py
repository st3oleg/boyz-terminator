"""7.3.16.2 · Ricalcolo offline delle sole estremità per la prova delle 16:45."""
import csv
import gzip
import json
import sys
from bisect import bisect_left, bisect_right
from datetime import datetime
from itertools import groupby
from math import dist

from prepara_guida import BASE, SRC, OUT

sys.path.insert(0, str(BASE.parent))
from modules.lane_memory import (LaneMemory, LIDAR_AHEAD_OF_ANTENNA_M, angle,
                                 latlon_to_local_xy, local, segments, world)
from modules.lidar_lane import estimate_lane


class Endpoints:
    def __init__(self):
        self.track = LaneMemory()
        self.visible = ()
        self.clear_lane()

    def clear_lane(self):
        self.previous = None
        self.far = [None, None]
        self.hits = 0
        self.confirmed = ()
        self.passed = False

    def update(self, t, pos, yaw, lane):
        # Riusa l'aggancio del Rover. Il superamento viene valutato qui,
        # senza interrompere il tracciamento della corsia prima della rotazione.
        track = self.track
        direction = track.direction
        if self.confirmed and direction is not None and not self.passed:
            if all(local(pos, direction, p)[1] < -.5 for p in self.confirmed):
                self.visible = self.confirmed
                self.passed = True
        track.candidate = None
        track.update(t, pos, yaw, lane)
        if track.direction is None:
            if direction is not None:
                self.clear_lane()
            return
        if direction is None:
            self.visible = ()
        if self.passed or lane.get("error") or angle(yaw-lane["angle"], track.direction) > 10:
            return

        tips = tuple(side[1] for side in segments(pos, track.direction, lane))
        def forward(p):
            return local(pos, track.direction, p)[1]

        if self.previous and .15 <= t-self.previous[0] < 1.5:
            old = self.previous[1]
            for i, p in enumerate(tips):
                if dist(p, old[i]) < .6:
                    # Due scansioni indipendenti devono sostenere il prolungamento.
                    supported = min(p, old[i], key=forward)
                    if self.far[i] is None or forward(supported) > forward(self.far[i]):
                        self.far[i] = supported
                        if self.confirmed and forward(supported) > forward(self.confirmed[i])+.6:
                            self.confirmed = ()
            stable = all(dist(p, q) < .55 for p, q in zip(tips, old))
        else:
            stable = False
        self.previous = t, tips
        ahead = [forward(p) for p in tips]
        near = (track.seen_ahead and local(track.start, track.direction, pos)[1] >= 1
                and max(ahead) <= 1.8 and abs(ahead[0]-ahead[1]) <= 1.2
                and all(q is None or dist(p, q) < .6 for p, q in zip(tips, self.far)))
        self.hits = (self.hits+1 if stable else 1) if near else 0
        if self.hits >= 3 and not self.confirmed:
            self.confirmed = tips


def sensors(full, origin):
    packets, gps, imu = [], {}, {}
    with gzip.open(SRC/full["sensors"]) as f:
        if json.loads(next(f))["capture_id"] != full["sensor_id"]:
            raise ValueError("ID sensori errato")
        for line in f:
            frame = json.loads(line)
            if frame["event"] == "stop":
                break
            for key, series in (("gps", gps), ("imu", imu)):
                item = frame[key]
                if item["valid"]:
                    series[item["last_update"]-origin] = item
            packets.extend((p["timestamp"]-origin, p["samples"]) for p in frame["lidar"])
        if frame["event"] != "stop" or frame["lost"] or len(packets) != frame["packets"]:
            raise ValueError("Registro sensori incompleto")
    return packets, gps, imu


def scan(packets, times, t):
    bins = {}
    for stamp, pts in packets[bisect_left(times, t-.15):bisect_right(times, t)]:
        for a, d, q in pts:
            bins[round(a*2) % 720] = (round(a, 2), d, q, round((t-stamp)*1000))
    points = [p for p in bins.values() if p[1] > 80]
    return estimate_lane(dict(age_ms=0 if bins else None, rays=len(bins), points=points))


def replay(meta):
    origin = meta["capture"]["video"]["time_origin"]
    full = meta["full_recording"]
    packets, gps, imu = sensors(full, origin)
    times = [p[0] for p in packets]
    fixes, headings = sorted(gps), sorted(imu)
    reference = gps[fixes[0]]
    model = Endpoints()
    last = None
    with (SRC/full["offsets"]).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            t = datetime.fromisoformat(row["campione_utc"]).timestamp()-origin
            actual = json.loads(row["memoria_json"] or "{}")
            result = dict(t=round(t*1000), ends=[], turning=actual.get("turning", False),
                          original=len(actual.get("ends", [])))
            j = bisect_right(headings, t)-1
            if "fix_ms" not in actual or j < 0 or t-headings[j] > .5:
                yield result
                continue
            target = t-actual["fix_ms"]/1000
            k = bisect_left(fixes, target)
            stamp = min(fixes[max(0,k-1):k+1], key=lambda x: abs(x-target))
            if not 0 <= t-stamp <= 1.5:
                yield result
                continue
            g = gps[stamp]
            yaw = imu[headings[j]]["heading_deg"]
            antenna = latlon_to_local_xy(g["lat"], g["lon"], reference["lat"], reference["lon"])
            pos = world(antenna, yaw, 0, LIDAR_AHEAD_OF_ANTENNA_M)
            if last and (t-last[0] > 3 or dist(pos, last[1]) > 4):
                model = Endpoints()
            last = t, pos
            model.update(t, pos, yaw, scan(packets, times, t))
            result["ends"] = [local(pos, yaw, p) for p in model.visible]
            result["confirmed"] = bool(model.confirmed)
            result["world"] = model.visible
            yield result


def main():
    mission, = SRC.glob("*.json")
    meta = json.loads(mission.read_bytes())
    rows = list(replay(meta))
    for turning, group in groupby(rows, lambda r: r["turning"]):
        if not turning:
            continue
        part = list(group)
        original = sum(r["original"] == 2 for r in part)
        simulated = sum(len(r["ends"]) == 2 for r in part)
        pairs = {r["world"] for r in part if r.get("world")}
        print(f'{part[0]["t"]}-{part[-1]["t"]} ms | originale {original}/{len(part)}'
              f' | simulazione {simulated}/{len(part)} | coppie distinte {len(pairs)}')
    payload = dict(origin=meta["capture"]["video"]["time_origin"],
                   rows=[dict(t=r["t"], ends=r["ends"]) for r in rows])
    OUT.mkdir(exist_ok=True, parents=True)
    tmp = OUT/"estremita.tmp"
    tmp.write_text("window.estremitaOffline="+json.dumps(payload, allow_nan=False)+";\n", encoding="ascii")
    tmp.replace(OUT/"estremita.js")


if __name__ == "__main__":
    main()
