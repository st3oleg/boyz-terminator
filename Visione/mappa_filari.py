"""Mappa locale 7.3.16.3 per il solo anello del 17 dicembre."""
import json
from itertools import groupby

import numpy as np

from estremita_guida import (SRC, OUT, LIDAR_AHEAD_OF_ANTENNA_M, latlon_to_local_xy,
                              replay, sensors)
from modules.pure_pursuit import EARTH_RADIUS_M


def interpolate(t, times, values, limit):
    i = np.searchsorted(times, t).clip(1, len(times)-1)
    valid = (t >= times[0]) & (t <= times[-1]) & (times[i]-times[i-1] <= limit)
    return np.interp(t, times, values), valid


def project(packets, gps, imu, *, with_starts=False):
    gt = np.array(sorted(gps))
    it = np.array(sorted(imu))
    ref = gps[gt[0]]
    origin = ref["lat"], ref["lon"]
    track = np.array([latlon_to_local_xy(gps[t]["lat"], gps[t]["lon"], *origin) for t in gt])
    t = np.array([stamp for stamp, _ in packets])
    east, fix = interpolate(t, gt, track[:, 0], 1.5)
    north, _ = interpolate(t, gt, track[:, 1], 1.5)
    yaw, heading = interpolate(t, it, np.unwrap(np.radians([imu[s]["heading_deg"] for s in it])), .5)
    idx = np.repeat(np.arange(len(t)), [len(b) for _, b in packets])
    az, mm = np.array([(a, d) for _, b in packets for a, d, _ in b]).T
    valid = (mm > 80) & np.isfinite(mm) & np.isfinite(az)
    use = valid & (fix & heading)[idx]
    stats = dict(rays=len(idx), returns=int(valid.sum()), projected=int(use.sum()))
    idx = idx[use]
    angles = yaw[idx]+np.radians(az[use])
    starts = np.column_stack((east, north)) + LIDAR_AHEAD_OF_ANTENNA_M*np.column_stack(
        (np.sin(yaw), np.cos(yaw)))
    hits = starts[idx]+mm[use,None]/1000*np.column_stack((np.sin(angles), np.cos(angles)))
    result = origin, track, gt, hits, t[idx], stats
    return (*result, starts[idx]) if with_starts else result


def axes(track):
    along = np.linalg.eigh(np.cov(track.T))[1][:, -1]
    if along[1] < 0:
        along = -along
    return np.array([[along[1], along[0]], [-along[0], along[1]]])


def runs(series):
    for ok, group in groupby(series, lambda p: p is not None):
        if ok:
            line = list(group)
            if len(line) >= 4:
                yield line


def reconstruct(track, hits, t):
    basis = axes(track)
    x, y = (hits @ basis).T
    # Picchi trasversali del vigneto. La distanza tra le file non è imposta.
    bins = np.arange(np.floor(x.min()), np.ceil(x.max())+.1, .1)
    counts, _ = np.histogram(x, bins)
    score = np.convolve(counts, np.ones(7), mode="same")
    # Limita le file ai bordi del tratto percorso. I ritorni esterni restano nella densità.
    cross = (track @ basis)[:, 0]
    score[(bins[:-1] < cross.min()-2) | (bins[:-1] > cross.max()+2)] = 0
    peaks = []
    limit = .24*score.max()
    while score.max() >= limit and limit > 0:
        k = score.argmax()
        peaks.append(bins[k]+.05)
        score[np.abs(bins[:-1]-bins[k]) < 2] = 0
    if len(peaks) != 4:
        raise ValueError(f"Attesi quattro filari in questa prova, trovati {len(peaks)}")
    peaks.sort()
    indices = np.argsort(y)
    y, x, t = y[indices], x[indices], t[indices]
    rows = [[] for _ in peaks]
    along = (track @ basis)[:, 1]
    for s in np.arange(np.ceil(along.min()), np.floor(along.max())+1):
        a,b = np.searchsorted(y, [s-.75, s+.75])
        for peak, row in zip(peaks, rows):
            values = x[a:b]
            mask = abs(values-peak) < .95
            point = None
            if mask.sum() >= 30:
                mask &= abs(values-np.median(values[mask])) < .22
                if mask.sum() >= 30 and len(np.unique(np.floor(t[a:b][mask]*2))) >= 5:
                    point = (float(np.median(values[mask])), s)
            row.append(point)
    lines = []
    for i, row in enumerate(rows):
        # Scarta i salti laterali en testata.
        original = row.copy()
        for j, p in enumerate(original):
            if p is None:
                continue
            nearby = [q[0] for q in original[max(0,j-3):j+4] if q is not None]
            if len(nearby) < 4 or abs(p[0]-np.median(nearby)) > .28:
                row[j] = None
        for run in runs(row):
            lines.append(("filari", i+1, np.array(run) @ basis.T))
    for i, (left,right) in enumerate(zip(rows, rows[1:])):
        center = [((a[0]+b[0])/2, a[1]) if a and b and 2.2 <= b[0]-a[0] <= 3.8 else None
                  for a,b in zip(left,right)]
        for run in runs(center):
            lines.append(("centri", i+1, np.array(run) @ basis.T))
    return lines, basis


def wgs84(point, origin):
    lat = origin[0]+np.degrees(point[1]/EARTH_RADIUS_M)
    lon = origin[1]+np.degrees(point[0]/EARTH_RADIUS_M)/np.cos(np.radians((lat+origin[0])/2))
    return [round(lon,9), round(lat,9)]


def main():
    mission, = SRC.glob("*.json")
    meta = json.loads(mission.read_bytes())
    epoch = meta["capture"]["video"]["time_origin"]
    origin, track, gt, hits, times, stats = project(*sensors(meta["full_recording"], epoch))
    lines, basis = reconstruct(track, hits, times)
    for i, run in enumerate(np.split(track, np.where(np.diff(gt)>1.5)[0]+1)):
        if len(run)>1:
            lines.append(("rtk", i+1, run))
    pairs = list(dict.fromkeys(r["world"] for r in replay(meta) if r.get("world")))
    for i, pair in enumerate(pairs):
        for p in pair:
            lines.append(("estremita", i+1, np.array([p])))
    features = []
    layers = []
    for kind, n, pts in lines:
        coords = [wgs84(p, origin) for p in pts]
        geom = dict(type="Point", coordinates=coords[0]) if len(pts)==1 else dict(type="LineString", coordinates=coords)
        features.append(dict(type="Feature", properties=dict(livello=kind, id=n, prova="17-12-2026 16:45:12",
                             simulazione=kind=="estremita", intermedia=kind=="centri" and n==2), geometry=geom))
        layers.append([kind,n,pts.round(3).tolist()])
        print(kind,n,len(pts), (pts[[0,-1]]@basis).round(2).tolist())
    print(stats)
    cells, amount = np.unique(np.rint(hits/.1).astype(int), axis=0, return_counts=True)
    view = dict(origin=origin, basis=basis.tolist(), stats=stats, layers=layers,
                density=np.column_stack((cells,amount)).tolist())
    OUT.mkdir(exist_ok=True, parents=True)
    for name,obj,prefix in [("filari.geojson",dict(type="FeatureCollection", features=features),""),
                            ("filari.js",view,"window.vigneto=")]:
        path = OUT/name
        tmp = path.with_suffix(".tmp")
        tmp.write_text(prefix+json.dumps(obj, allow_nan=False, separators=(",",":")),encoding="ascii")
        tmp.replace(path)


if __name__ == "__main__":
    main()
