"""Analisi indipendente 7.7.7. Eseguire dopo verifica_prove.py."""
import csv
import json
import subprocess
import cv2
import numpy as np
from prepara_guida import BASE, SRC, prepare
from sincronia_visione import packets

OUT = BASE/"risultati/verifica_777"


def sparse(points, origin):
    fixes, imu = [], []
    for p in points:
        if p["rtk_status"] != "FIX":
            continue
        fixes.append(dict(t=round((p["fix_timestamp"]-origin)*1000),xy=[p["lat"],p["lon"]]))
        t = p["timestamp"]
        heading = p.get("heading_deg")
        if heading is None and p.get("imu_yaw_deg") is not None and 0 <= p["imu_age_seconds"] <= .5:
            heading = (4.1-p["imu_yaw_deg"])%360
            t -= p["imu_age_seconds"]
        if heading is not None:
            imu.append(dict(t=round((t-origin)*1000),heading=heading))
    # Interpolazione offline sul percorso angolare breve, senza colmare buchi lunghi.
    angles = []
    for a,b in zip(imu,imu[1:]):
        angles.append(a)
        dt = b["t"]-a["t"]
        if 0 < dt <= 1500:
            delta = (b["heading"]-a["heading"]+180)%360-180
            for k in range(50,dt,50):
                angles.append(dict(t=a["t"]+k,heading=(a["heading"]+delta*k/dt)%360))
    return dict(route=[fixes[0]["xy"]],fixes=fixes,imu=angles+imu[-1:],drive=[],offsets=[])


def raw(path, origin, expected):
    count = 0
    with path.open() as f:
        for line in f:
            p = json.loads(line)
            count += 1
            yield (p["timestamp"]-origin)*1000,p["samples"]
    if count != expected:
        raise ValueError(f"{path} pacchetti {count}/{expected}")


def scans(times, stream):
    bins, rows, stamps = {}, [], []
    item = next(stream,None)
    prev = float("-inf")
    for t in times:
        while item and round(item[0]) <= t:
            stamp, points = item
            if stamp < prev:
                raise ValueError("Tempi LiDAR fuori ordine")
            prev = stamp
            for a,d,_ in points:
                bins[round(a*2)%720] = (stamp,a,d)
            item = next(stream,None)
        current = [v for v in bins.values() if t-round(v[0])<=150 and v[2]>80]
        rows.append([[a,d] for _,a,d in current])
        stamps.append([round(s,3) for s,_,_ in current])
    for _ in stream:
        pass
    return dict(scans=rows,stamps=stamps)


def run(src):
    folder = src.parent
    meta = json.loads(next(folder.glob("*.json")).read_bytes())
    data = json.loads((OUT/(folder.name+".json")).read_bytes())
    cap = meta["capture"]
    origin = data["origin"]
    if origin != cap["video"]["time_origin"] or len(data["times"])!=cap["video"]["frames"]:
        raise ValueError("Video diverso")
    full = meta.get("full_recording")
    data["full"] = bool(full)
    if full:
        data.update(prepare(folder,telemetry_only=True))
        stream = packets(folder/full["sensors"],full["sensor_id"],origin)
    else:
        data.update(sparse(meta["points"],origin))
        stream = raw(next(folder.glob("*lidar.jsonl")),origin,cap["lidar"]["packets"])
    data.update(scans(data["times"],stream))
    return json.loads(subprocess.check_output(["node",str(BASE/"verifica_777.js")],
                      input=json.dumps(data,allow_nan=False).encode()))


def save(name, rows):
    with (OUT/name).open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def gallery(src, targets, filename):
    data=json.loads((OUT/(src.parent.name+".json")).read_bytes())
    first=data["times"][0]
    chosen={s["frame"]:s for s in
            (min(data["samples"],key=lambda x:abs(x["t"]-first-t)) for t in targets)}
    images=[]
    cap=cv2.VideoCapture(str(src))
    try:
        for i in range(max(chosen)+1):
            if not cap.grab():
                raise ValueError(f"Fotogramma mancante {i}")
            if i not in chosen:
                continue
            s=chosen[i]
            ok,image=cap.retrieve()
            if not ok:
                raise ValueError(i)
            for b in s["boxes"]:
                cv2.rectangle(image,b["box"][:2],b["box"][2:],(0,255,255),3)
            label=f'{(s["t"]-first)/1000:.2f} s'
            cv2.rectangle(image,(0,0),(170,46),(12,20,27),-1)
            cv2.putText(image,label,(10,34),0,1,(255,255,255),2)
            images.append(cv2.resize(image,(400,300)))
    finally:
        cap.release()
    if len(images)!=len(targets) or not cv2.imwrite(str(OUT/filename),
            np.vstack([np.hstack(images[i:i+3]) for i in range(0,len(images),3)])):
        raise ValueError(filename)


def main():
    summary, events, samples = [], [], []
    for src in sorted((BASE/"registrazioni").rglob("*.mkv"),key=lambda f:not f.parent.name.startswith("Disteso")):
        if src.parent == SRC:
            continue
        name=src.parent.name
        r=run(src)
        e,v=r["events"],r["video"]
        if name.startswith("Disteso_Lontano"):
            gallery(src,[14000,20000,22000,23600,26000,26600],"disteso_777.jpg")
        if "16-41-35" in name:
            gallery(src,[x["spatial"] if x["spatial"] is not None else x["time"]
                         for x in e if x["time"] is not None],"anello_777.jpg")
        events.extend(dict(prova=name,**x) for x in e)
        samples.extend(dict(prova=name,**x) for x in v)
        row=dict(prova=name,completa=r["full"],frame=r["frames"],posa=r["pose"],lidar=r["lidar"],
                 campioni=len(v),yolo=sum(bool(x["boxes"]) for x in v),
                 associati=sum(bool(x["associated"]) for x in v),rossi=len(e),
                 **{k:sum(x[k] is not None for x in e) for k in ("time","packets","spatial","id")})
        summary.append(row)
        print(*row.values(),flush=True)
    save("riepilogo.csv",summary)
    save("episodi.csv",events)
    save("campioni.csv",samples)
    (OUT/"prove.js").write_text("window.prove777="+json.dumps(summary)+";\n",encoding="ascii")


if __name__=="__main__":
    main()
