"""Genera due livelli indipendenti di rilevamento a 5 Hz sui tempi originali."""
import json
import os
from prepara_guida import BASE, OUT, SRC

os.environ.setdefault("YOLO_CONFIG_DIR", str(BASE / ".cache"))
import cv2
import torch
from ultralytics import YOLO


def predict():
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    times = json.loads((OUT/"dati.js").read_text("ascii").split("(", 1)[1][:-3])["times"]
    models = [YOLO(BASE/"modelli"/name) for name in ("yolo11n.pt", "yolo11n-pose.pt")]
    torch.set_num_threads(4)
    cap = cv2.VideoCapture(str(next(SRC.glob("*.mkv"))))
    samples = []
    due = times[0]
    for i, t in enumerate(times):
        if not cap.grab():
            raise ValueError(f"Fotogramma mancante {i}")
        if t < due:
            continue
        due += 200
        ok, image = cap.retrieve()
        if not ok:
            raise ValueError(i)
        row = dict(t=t, frame=i)
        for key, model in zip(("boxes", "poses"), models):
            result = model.predict(image, classes=[0], imgsz=320, conf=.5, verbose=False, device="cpu")[0]
            detections = []
            for j, b in enumerate(result.boxes.data.tolist()):
                det = dict(box=[round(x) for x in b[:4]], score=round(b[4]*100))
                if key == "poses":
                    det["points"] = [[round(x), round(y)] if p >= .5 else None
                                     for x, y, p in result.keypoints.data[j].tolist()]
                detections.append(det)
            row[key] = detections
        samples.append(row)
        if len(samples)%500 == 0:
            print(len(samples), flush=True)
    cap.release()
    payload = json.dumps(samples, separators=(",", ":"), allow_nan=False)
    (OUT/"persone.js").write_text("window.personeGuida="+payload+";\n", encoding="ascii")
    print(len(samples), [sum(bool(r[k]) for r in samples) for k in ("boxes", "poses")])


if __name__ == "__main__":
    predict()
