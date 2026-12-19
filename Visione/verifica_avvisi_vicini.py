"""7.7.3 · Estrae dai pacchetti originali i raggi vicini agli otto minimi di riferimento."""
import csv
import json
from statistics import median
from sincronia_visione import OUT, SRC, packets

# Frame iniziale, frame del minimo e distanza in mm, fascia 1 m e persistenza 200 ms.
CASES = [(4434, 4437, 256), (4512, 4512, 256), (6199, 6199, 661.25),
         (6207, 6207, 618.25), (7139, 7139, 512), (7761, 7761, 861.5),
         (7797, 7797, 352.5), (7800, 7800, 450.5)]


def main():
    mission, = SRC.glob("*.json")
    meta = json.loads(mission.read_bytes())
    full = meta["full_recording"]
    data = json.loads((OUT/"dati.js").read_text("ascii").split("(", 1)[1][:-3])
    if data["origin"] != meta["capture"]["video"]["time_origin"]:
        raise ValueError("Origine video incoerente")
    times = data["times"]
    steps, records, found = [], [], set()
    for t, points in packets(SRC/full["sensors"], full["sensor_id"], data["origin"]):
        if len(points)<2:
            continue
        step = (points[1][0]-points[0][0])%360
        steps.append(step)
        for start, frame, distance in CASES:
            delta = t-times[frame-1]
            if not -2000 <= delta <= 1000:
                continue
            zeros = sum(d>80 and q==0 and d%256==0 for a,d,q in points)
            for a,d,q in points:
                angle = (a+180)%360-180
                if abs(angle)>90 or not 80<d<=2000:
                    continue
                match = -150<=delta<=0 and d==distance
                if match:
                    found.add(start)
                records.append(dict(inizio=start, frame_min=frame, pts_min_ms=times[frame-1],
                                    pacchetto_ms=round(t,3), delta_ms=round(delta,3),
                                    angolo_gradi=round(angle,3), distanza_mm=d, qualita=q,
                                    passo_iniziale_gradi=round(step,3), multipli_256_q0=zeros,
                                    compatibile_minimo=int(match)))
    if found!={r[0] for r in CASES}:
        raise ValueError("Minimi non riscontrati nel registro")
    print("Passo iniziale mediano", round(median(steps),3), "gradi su",len(steps),"pacchetti")
    print("Passo oltre 3 gradi",sum(x>3 for x in steps))
    with (OUT/"avvisi_vicini.csv").open("w",encoding="utf-8-sig",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=records[0],delimiter=";")
        writer.writeheader()
        writer.writerows(records)
    print(len(found),"minimi riscontrati,",len(records),"raggi nelle finestre sovrapposte")


if __name__=="__main__":
    main()
