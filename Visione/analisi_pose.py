"""Estrae pose COCO dai filmati originali senza modificare i CSV."""
import argparse
import json
from pathlib import Path

import cv2
from rilevatore import BASE, YOLO


def analizza(folder, model):
    mission, = folder.glob("*.json")
    capture = json.loads(mission.read_text(encoding="utf-8"))["capture"]
    src = folder / (mission.stem + "-video.mkv")
    out = BASE / "risultati" / folder.name
    out.mkdir(exist_ok=True, parents=True)
    poses = []
    video = cv2.VideoCapture(str(src))
    try:
        if not video.isOpened():
            raise ValueError(f"Video non leggibile: {src}")
        while True:
            ok, frame = video.read()
            if not ok:
                break
            result = model.predict(frame, conf=0.30, imgsz=640, device="cpu", verbose=False)[0]
            detections = []
            for box, points in zip(result.boxes.xyxy.tolist(), result.keypoints.data.tolist(), strict=True):
                detections.append([list(map(round,box)),
                    [[round(x),round(y),round(c,3)] for x,y,c in points]])
            poses.append(detections)
            if len(poses) % 500 == 0:
                print(folder.name,len(poses),flush=True)
    finally:
        video.release()
    if not poses or len(poses) != capture["video"]["frames"]:
        raise ValueError(f"Conteggio inatteso: {len(poses)}")
    dest = out / "pose.json"
    tmp = dest.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(dict(source=src.name, frames=poses),separators=(",",":")),encoding="utf8")
    tmp.replace(dest)
    print(folder.name, len(poses), sum(map(bool,poses)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cartelle", type=Path, nargs="+")
    args = parser.parse_args()
    weights = BASE / "modelli" / "yolo11n-pose.pt"
    if not weights.is_file():
        parser.error(f"Pesi mancanti: {weights}")
    model = YOLO(str(weights))
    for folder in args.cartelle:
        analizza(folder, model)
