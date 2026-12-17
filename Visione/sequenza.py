"""Analisi completa di una sessione Video + LiDAR sul PC."""
import argparse
import csv
import json
from pathlib import Path

import cv2
from esporta import esporta
from rilevatore import BASE, carica_modello, persone


def analizza(cartella):
    missione, = cartella.glob("*.json")
    meta = json.loads(missione.read_text(encoding="utf-8"))["capture"]
    sorgente = cartella / (missione.stem + "-video.mkv")
    out = BASE / "risultati" / cartella.name
    out.mkdir(parents=True, exist_ok=True)
    modello = carica_modello()
    video = cv2.VideoCapture(str(sorgente))
    if not video.isOpened():
        raise ValueError(f"Video non leggibile: {sorgente}")
    dati = []
    try:
        while True:
            ok, frame = video.read()
            if not ok:
                break
            ms = round(video.get(cv2.CAP_PROP_POS_MSEC))
            r = persone(modello, frame)
            dati.append((ms, r.boxes.data.tolist(), r.speed["inference"]))
            if len(dati) % 200 == 0:
                print(len(dati), flush=True)
    finally:
        video.release()
    if not dati or len(dati) != meta["video"]["frames"]:
        raise ValueError(f"Conteggio video inatteso: {len(dati)}")
    with (out / "rilevamenti.csv").open("w", newline="", encoding="utf-8") as file:
        csvout = csv.writer(file)
        csvout.writerow(["frame", "tempo_ms", "persone", "confidenza", "x1", "y1", "x2", "y2", "inferenza_ms"])
        for i, (ms, boxes, latenza) in enumerate(dati, 1):
            for box in boxes or [None]:
                valori = [round(box[4], 4), *map(round, box[:4])] if box else [""] * 5
                csvout.writerow([i, ms, len(boxes), *valori, round(latenza, 2)])
    print(len(dati), sum(bool(d[1]) for d in dati), flush=True)
    esporta(sorgente, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cartella", type=Path)
    analizza(parser.parse_args().cartella)
