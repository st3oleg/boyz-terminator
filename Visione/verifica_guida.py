"""Fase 7.3.16. Indicatori delle singole svolte sul CSV originale e sulla posa interpolata."""
import itertools
import json
from datetime import datetime, timedelta, timezone

import numpy as np
from prepara_guida import OUT


def analyze(data):
    rows = data["offsets"]
    fixes = data["fixes"]
    imu = data["imu"]
    xy = np.array([f["xy"] for f in fixes])
    pos = (xy-xy[0])[:, ::-1]*[111320*np.cos(np.radians(xy[0,0])),111132]
    gps_t = np.array([f["t"] for f in fixes])
    imu_t = np.array([i["t"] for i in imu])
    yaw = np.unwrap(np.radians([i["heading"] for i in imu]))

    def stamp(t):
        return datetime.fromtimestamp(data["origin"]+t/1000, timezone(timedelta(hours=1))).strftime("%H:%M:%S.%f")[:-3]

    def stats(values):
        if not values:
            return None
        a = np.array(values)*100
        return dict(n=len(a), median_cm=round(float(np.median(a)),2),
                    abs_cm=np.round(np.percentile(abs(a),[50,95,100]),2).tolist())

    def deviations(group):
        return {key: stats([o[key] for o in group if o[key] is not None])
                for key in ["rtk_dx_m","scarto_dx_m","lidar_meno_rtk_m"]}

    def projection(t):
        for times, limit in [(gps_t,1500),(imu_t,500)]:
            k = times.searchsorted(t)
            if not 0 < k < len(times) or times[k]-times[k-1] > limit:
                return None
        heading = np.interp(t,imu_t,yaw)
        antenna = np.array([np.interp(t,gps_t,a) for a in pos.T])
        c,s = np.cos(heading),np.sin(heading)
        rot = np.array([[c,-s],[s,c]])
        return lambda p: antenna + (np.array(p)+[0,.43])@rot

    def turn(group):
        t0,t1 = group[0]["t"], group[-1]["t"]
        history = {}
        ends = []
        visible = []
        for o in group:
            mem = o["memory"]
            lines = np.array(mem["lines"])
            visible.append(len(lines))
            project = projection(o["t"])
            if project is None:
                continue
            # La lunghezza di un segmento rigido non cambia con la posa. Escludi collisioni.
            lengths = np.linalg.norm(lines[:,1]-lines[:,0],axis=1).round(5).tolist()
            for line,key in zip(lines,lengths):
                if lengths.count(key)==1:
                    history.setdefault(key,[]).append(project(line))
            if len(mem["ends"])==2:
                ends.append(project(mem["ends"]))
        # Mantieni solo segmenti riconoscibili durante tutta la svolta.
        stable = [a for a in history.values() if len(a)==len(group)]
        def spread(series):
            a = np.array(series)
            residual = np.linalg.norm(a-np.median(a,axis=0),axis=-1)
            return stats(residual.ravel().tolist())
        return dict(start=stamp(t0), end=stamp(t1), frame=int(np.searchsorted(data["times"],t0))+1,
                    seconds=(t1-t0)/1000, rows=len(group),
                    rotation=round(float(np.degrees(np.interp(t1,imu_t,yaw)-np.interp(t0,imu_t,yaw))),1),
                    lines=[min(visible),max(visible)], common=len(stable),
                    purple=spread(np.array(stable).transpose(1,0,2,3)) if stable else None,
                    orange_rows=len(ends), orange=spread(ends) if ends else None,
                    offsets=deviations(group))

    turning = lambda o: bool(o["memory"].get("turning"))
    groups = [list(g) for k,g in itertools.groupby(rows,turning) if k]
    pairs = [o for o in rows if o["lidar_meno_rtk_m"] is not None and not turning(o)]
    return dict(all=deviations(rows),paired_outside_turns=deviations(pairs),
                turns=[turn(g) for g in groups])


if __name__ == "__main__":
    data = json.loads((OUT/"dati.js").read_text("ascii").split("(",1)[1][:-3])
    report = analyze(data)
    (OUT/"verifica.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(json.dumps(report))
