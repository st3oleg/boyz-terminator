"""Rilevamento offline di persone con i pesi locali YOLO11n."""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
os.environ.setdefault("YOLO_CONFIG_DIR", str(BASE / ".cache"))
os.environ.setdefault("YOLO_OFFLINE", "true")

from ultralytics import YOLO


def carica_modello():
    pesi = BASE / "modelli" / "yolo11n.pt"
    if not pesi.is_file():
        raise FileNotFoundError(pesi)
    return YOLO(str(pesi))


def persone(modello, frame):
    return modello.predict(frame, classes=[0], conf=0.30, imgsz=640,
                            device="cpu", verbose=False)[0]
