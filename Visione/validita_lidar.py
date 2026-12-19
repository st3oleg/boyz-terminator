"""7.7.4 · Maschere diagnostiche per il replay, senza modificare le scansioni."""
from bisect import bisect_right
from collections import Counter, deque
import csv
import json
import math
from sincronia_visione import packets, SRC, OUT


def flags(points):
    step = (points[1][0]-points[0][0])%360 if len(points)>1 else None
    quantized = sum(d>80 and q==0 and d%256==0 for _,d,q in points)
    unusual = step is not None and not .45 <= step <= 1.5
    strong = unusual and quantized >= 3
    broad = strong or (step is not None and step>3) or quantized >= 3
    return step, quantized, int(strong)+int(broad)


def position_reader(data):
    fixes, imu = data["fixes"], data["imu"]
    gt, it = [[p["t"] for p in seq] for seq in (fixes,imu)]
    lat, lon = fixes[0]["xy"]
    def pose(t):
        j, k = bisect_right(gt,t)-1, bisect_right(it,t)-1
        if j<0 or k<0 or t-gt[j]>1500 or t-it[k]>500:
            return None
        a,b = fixes[j]["xy"]
        if j+1<len(gt) and gt[j+1]-gt[j]<=1500:
            f=(t-gt[j])/(gt[j+1]-gt[j])
            u,v=fixes[j+1]["xy"]
            a,b=a+(u-a)*f,b+(v-b)*f
        yaw=math.radians(imu[k]["heading"])
        return ((b-lon)*111320*math.cos(math.radians(lat))+.43*math.sin(yaw),
                (a-lat)*111132+.43*math.cos(yaw), yaw)
    return pose


def world(pose,angle,mm):
    e,n,yaw=pose
    a=yaw+math.radians(angle)
    return e+math.sin(a)*mm/1000,n+math.cos(a)*mm/1000


def supported(xy,t,history):
    return any(60<=t-stamp<=350 and (xy[0]-x)**2+(xy[1]-y)**2<=.18**2
               for stamp,x,y in history)


def audit(data,stream,stamps=None):
    pose=position_reader(data)
    history=deque()
    bins={}
    diagnostics=[]
    masks={}
    counts=Counter()
    def consume(t,points):
        step,k,level=flags(points)
        counts["packets"]+=1
        counts["single"]+=step is None
        ref=pose(t)
        while history and t-history[0][0]>350:
            history.popleft()
        kept=removed=0
        for a,d,q in points:
            mask=0
            if d>80 and ref:
                xy=world(ref,a,d)
                if level:
                    if supported(xy,t,history):
                        kept+=1
                    else:
                        removed+=1
                        mask=level
                else:
                    history.append((t,*xy))
            # Un raggio escluso invalida la sua direzione, senza ripescare dati precedenti.
            bins[round(a*2)%720]=(t,a,d,mask)
        if level:
            counts["broad"]+=1
            counts["strong"]+=level==2
            diagnostics.append(dict(pts_ms=round(t,3),passo=round(step,5),multipli_q0=k,
                                    prudente=int(level==2),posa=int(ref is not None),
                                    riscontri=kept,senza_riscontri=removed))
    stream=iter(stream)
    item=next(stream,None)
    for i,t in enumerate(data["times"]):
        while item and round(item[0])<=t:
            consume(*item)
            item=next(stream,None)
        visible=[v for v in bins.values() if t-round(v[0])<=150 and v[2]>80]
        if stamps is not None:
            stamps.append([round(v[0],3) for v in visible])
        current=[(a,d,mask) for _,a,d,mask in visible]
        if [[a,d] for a,d,_ in current]!=data["scans"][i]:
            raise ValueError(f"Scansione non allineata al frame {i+1}")
        bad=[[j,mask] for j,(_,_,mask) in enumerate(current) if mask]
        if bad:
            masks[i]=bad
    if item:
        consume(*item)
    for item in stream:
        consume(*item)
    return dict(origin=data["origin"],frames=len(data["times"]),counts=counts,masks=masks),diagnostics


def main():
    mission,=SRC.glob("*.json")
    meta=json.loads(mission.read_bytes())
    full=meta["full_recording"]
    data=json.loads((OUT/"dati.js").read_text("ascii").split("(",1)[1][:-3])
    if data["origin"]!=meta["capture"]["video"]["time_origin"]:
        raise ValueError("Origine diversa")
    stamps=[]
    result,log=audit(data,packets(SRC/full["sensors"],full["sensor_id"],data["origin"]),stamps)
    with (OUT/"tempi_raggi.js").open("w",encoding="ascii") as out:
        out.write("window.tempiRaggi=")
        json.dump(dict(origin=data["origin"],times=data["times"],stamps=stamps),out,separators=(",",":"))
        out.write(";\n")
    with (OUT/"pacchetti_sospetti.csv").open("w",encoding="utf-8-sig",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=["pts_ms","passo","multipli_q0","prudente","posa",
                                              "riscontri","senza_riscontri"],delimiter=";")
        writer.writeheader()
        writer.writerows(log)
    (OUT/"validita.js").write_text("window.validitaLidar="+json.dumps(result)+";\n",encoding="ascii")
    print(result["counts"],len(result["masks"]),"frame con raggi sospetti")


if __name__=="__main__":
    main()
