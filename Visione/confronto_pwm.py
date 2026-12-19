"""7.3.17 · Confronto offline per distanza, prova del 17 dicembre."""
import csv
import gzip
import json
from datetime import datetime

import numpy as np
from mappa_filari import SRC, OUT, latlon_to_local_xy


def utc(s):
    return datetime.fromisoformat(s.replace("Z","+00:00")).timestamp()


def read_run(folder, guide, segment, pwm, view):
    source, = SRC.parent.glob("Anello_2026-12-17_"+folder+"*")
    file, = SRC.parent.rglob(guide+"*PWMvariabile.csv")
    with file.open(encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if int(r["segmento"]) == segment]
    if any(int(r["pwm_slider_pct"]) != pwm or int(r["campioni_mancanti_segmento"]) for r in rows):
        raise ValueError("PWM diverso o guida incompleta")
    gps, imu = {}, {}
    archive, = source.glob("*.sensori.jsonl.gz")
    with gzip.open(archive) as f:
        start = json.loads(next(f))
        if abs(start["timestamp"]-utc(rows[0]["utc"])) > 1:
            raise ValueError("Registro non allineato")
        for line in f:
            frame = json.loads(line)
            if frame["event"] == "stop":
                break
            g, i = frame["gps"], frame["imu"]
            if g["valid"] and g["rtk_status"]=="FIX":
                gps[g["last_update"]] = latlon_to_local_xy(g["lat"],g["lon"],*view["origin"])
            if i["valid"]:
                imu[i["last_update"]] = i["heading_deg"]
        if frame["event"]!="stop" or frame["lost"]:
            raise ValueError("Sensori incompleti")
    with archive.with_name(archive.name.replace(".sensori.jsonl.gz",".csv")).open(encoding="utf-8-sig") as f:
        lidar = [(utc(r["campione_utc"]),float(r["scarto_dx_m"])*100)
                 for r in csv.DictReader(f) if r["supporto"]=="buono" and r["scarto_dx_m"]]
    return gps,imu,rows,lidar


def reference(view):
    mission, = SRC.glob("*.json")
    meta = json.loads(mission.read_bytes())
    with (SRC/meta["full_recording"]["drive"]).open(encoding="utf-8") as f:
        points = json.loads(next(f))["reference"]["points"]
    return np.array([latlon_to_local_xy(p["lat"],p["lon"],*view["origin"]) for p in points]) @ view["basis"]


def compare(run, view, route, side, start, end):
    gps,imu,rows,lidar = run
    times = np.array(sorted(gps))
    x,y = (np.array([gps[t] for t in times]) @ view["basis"]).T
    # Coordinate longitudinali crescenti nel verso di marcia.
    sign = 1 if side==3 else -1
    s = np.arange(start,end+0.1,.5)*sign
    s.sort()
    def select(u,v):
        z = v*sign
        return (abs(u-(6 if side==3 else 0))<1.5)&(z>=s[0]-1)&(z<=s[-1]+1)
    take = select(x,y)
    z = y[take]*sign
    if (z.min()>s[0] or z.max()<s[-1] or np.any(np.diff(z)<=0)
            or np.diff(times[take]).max()>1.5):
        raise ValueError("Tratto RTK non continuo")
    t = np.interp(s,z,times[take])
    along = np.interp(s,z,x[take])
    a,b = route.T
    valid = select(a,b)
    if not np.all(np.diff(b[valid]*sign)>0):
        raise ValueError("Riferimento ambiguo")
    err = 100*(along-np.interp(s,b[valid]*sign,a[valid]))*sign
    it = sorted(imu)
    yaw = np.degrees(np.interp(t,it,np.unwrap(np.radians([imu[k] for k in it]))))
    if np.diff([k for k in it if t[0]-.2<=k<=t[-1]+.2]).max()>.5:
        raise ValueError("IMU discontinua")
    # Mediana delle letture LiDAR per ciascun metro percorso.
    lt,offset = np.array(lidar).T
    distances = np.interp(lt,t,s,left=-np.inf,right=np.inf)
    centers = []
    for pos in s[:-1:2]:
        values = offset[(distances>=pos)&(distances<pos+1)]
        centers.append(float(np.median(values)) if len(values) else np.nan)
    drive = [r for r in rows if t[0]<=utc(r["utc"])<t[-1]]
    straight = [r for r in drive if r["stato"]=="rettilineo" and r["pwm_obiettivo_pct"]
                and r["pre_curva_o_fine"]=="false" and r["rallentamento"]=="false"]
    pwm = [np.mean([float(r["pwm_sx_pct"]),float(r["pwm_dx_pct"])]) for r in straight]
    below = sum(min(float(r["pwm_sx_pct"]),float(r["pwm_dx_pct"])) < 50 for r in straight)
    blocks = []
    for i in range(0,end-start,2):
        j = min(i+2,end-start)
        section = slice(2*i,2*j+1)
        blocks.append(dict(start=i,end=j,speed=(j-i)/(t[2*j]-t[2*i]),
                           rtk=np.median(abs(err[section])),
                           yaw=np.sqrt(np.mean(np.diff(yaw[section][::2])**2)),
                           lateral=np.sqrt(np.mean(np.diff(err[section][::2])**2))))
    return dict(m=end-start, seconds=t[-1]-t[0], speed=(end-start)/(t[-1]-t[0]),
                blocks=blocks, below50=below, straight_samples=len(straight),
                fix=int(((times>=t[0])&(times<=t[-1])).sum()), pwm=np.median(pwm),
                straight_pct=100*len(straight)/len(drive), rtk_cm=np.percentile(abs(err),[50,95]).tolist(),
                centers=np.array(centers),
                yaw_rms_deg=np.sqrt(np.mean(np.diff(yaw[::2])**2)),
                lateral_rms_cm=np.sqrt(np.mean(np.diff(err[::2])**2)))


def main():
    view = json.loads((OUT/"filari.js").read_bytes().split(b"=",1)[1])
    route = reference(view)
    configs = {40:("16-01-39","B_Guida",1),58:("16-04-53","B_Guida",2),60:("16-45-12","Guida_",3)}
    runs = {p:read_run(*cfg,p,view) for p,cfg in configs.items()}
    report = {}
    for side,start,end,levels in [(3,-61,13,(58,60)),(1,-65,-57,(40,60)),
                                  (3,-61,-24,(58,60)),(3,-24,13,(58,60))]:
        pair = {p:compare(runs[p],view,route,side,start,end) for p in levels}
        common = np.isfinite([r["centers"] for r in pair.values()]).all(axis=0)
        if not common.any():
            raise ValueError("Nessuna sezione LiDAR comune")
        for level,result in pair.items():
            values = result.pop("centers")
            for block in result["blocks"]:
                segment = slice(block["start"],block["end"])
                subset = values[segment][common[segment]]
                block["lidar"] = np.median(abs(subset)) if len(subset) else None
            centers = values[common]
            result["lidar_cm"] = np.percentile(abs(centers),[50,95]).tolist()
            result["lidar_m"] = len(centers)
            report[f"corsia{side}_{start}_{end}_PWM{level}"] = result
            print(side,level,result["below50"],len(result["blocks"]),len(centers))
    (OUT/"confronto_pwm.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="ascii")
    (OUT/"confronto_pwm.js").write_text("window.provePWM="+json.dumps(report,allow_nan=False),encoding="ascii")


if __name__=="__main__":
    main()
