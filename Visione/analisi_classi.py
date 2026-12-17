"""Analisi multiclasse dei filmati locali, un fotogramma alla volta."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import cv2
import psutil
from rilevatore import BASE, carica_modello


def analizza(folder, model):
    mission, = folder.glob("*.json")
    capture = json.loads(mission.read_text(encoding="utf-8"))["capture"]
    src = folder / (mission.stem + "-video.mkv")
    out = BASE / "risultati" / folder.name
    out.mkdir(exist_ok=True, parents=True)
    dest = out / "classi.csv"
    tmp = dest.with_suffix(".csv.tmp")
    video = cv2.VideoCapture(str(src))
    process = psutil.Process()
    counts = Counter()
    n = 0
    try:
        if not video.isOpened():
            raise ValueError(f"Video non leggibile: {src}")
        with tmp.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["frame","tempo_ms","confidenza","x1","y1","x2","y2","classe"])
            while True:
                ok, frame = video.read()
                if not ok:
                    break
                n += 1
                ms = round(video.get(cv2.CAP_PROP_POS_MSEC))
                result = model.predict(frame, conf=0.30, imgsz=640, device="cpu", verbose=False)[0]
                boxes = result.boxes.data.tolist()
                if not boxes:
                    writer.writerow([n, ms, "", "", "", "", "", ""])
                for x,y,u,v,score,label in boxes:
                    name = model.names[int(label)]
                    counts[name] += 1
                    writer.writerow([n, ms, round(score,4), *map(round,(x,y,u,v)), name])
                if n % 500 == 0:
                    print(n, "RAM MiB", round(process.memory_info().rss / 2**20), flush=True)
    finally:
        video.release()
    if not n or n != capture["video"]["frames"]:
        raise ValueError(f"Fotogrammi inattesi: {n}")
    tmp.replace(dest)
    mem = process.memory_info()
    print(folder.name, n, counts, "RSS MiB", round(mem.rss / 2**20),
          "picco Windows MiB", round(getattr(mem,"peak_wset",0) / 2**20), flush=True)


if __name__ == "__main__":
    model = carica_modello()
    for path in sys.argv[1:]:
        analizza(Path(path), model)
