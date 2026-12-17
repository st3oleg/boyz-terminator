"""Confronta gli intervalli del test soglie. I numeri non sono annotazioni manuali."""
import csv
import json
from pathlib import Path
from itertools import groupby
from benchmark_pi import BASE, SIZES


def match(a,b):
    w = max(0, min(a[2],b[2])-max(a[0],b[0]))
    h = max(0, min(a[3],b[3])-max(a[1],b[1]))
    area = lambda box: (box[2]-box[0])*(box[3]-box[1])
    return w*h >= 0.30*(area(a)+area(b)-w*h)


def misura(path):
    hits = false = recovered = false_confirmed = 0
    with path.open(encoding="utf8") as file:
        for clip, frames in groupby(csv.DictReader(file),key=lambda r:r["clip"]):
            prev = []
            for n,row in enumerate(frames,1):
                if int(row["frame"]) != n:
                    raise ValueError("Sequenza incompleta")
                boxes = json.loads(row["boxes"])
                if clip.startswith("g") and (n<=347 or n>=1417):
                    large = [b for b in boxes if b[3]-b[1]>150]
                    hits += bool(large)
                    recovered += any(match(a,b) for a in large for b in prev)
                elif clip.startswith("Filare") or 401<=n<=1400:
                    false += bool(boxes)
                    false_confirmed += any(match(a,b) for a in boxes for b in prev)
                prev = boxes
            if n != (1845 if clip.startswith("g") else 2127):
                raise ValueError("Video incompleto")
    return [hits, recovered, false, false_confirmed]


if __name__ == "__main__":
    folder = BASE/"risultati/benchmark_pi"
    data = [[w,h,*misura(folder/f"persone_{w}.csv")] for w,h in SIZES.items()]
    with (folder/"qualita.csv").open("w",encoding="utf-8-sig",newline="") as out:
        writer=csv.writer(out,delimiter=";")
        writer.writerow(["larghezza","altezza","rilevati_su_776","confermati_su_776",
                         "segnalati_su_3127_vuoti","confermati_su_3127_vuoti"])
        writer.writerows(data)
    print(data)
