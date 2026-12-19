"""Fase 7.7.8 · Confronto indipendente dal LiDAR su fotogrammi originali."""
import json
import subprocess
from verifica_prove import BASE, YOLO, cv2, torch, video_data

OUT = BASE/"risultati/disteso_778"
SIZES = (320,416,640)


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    src, = (BASE/"registrazioni").glob("Disteso_Lontano_2026-12-17_09-37-18/*.mkv")
    meta = json.loads(next(src.parent.glob("*.json")).read_bytes())["capture"]["video"]
    model = YOLO(BASE/"modelli/yolo11n.pt")
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    runs = {}
    for size in SIZES:
        data = video_data(src,meta,model,size)
        first = data["times"][0]
        samples = data["samples"]
        for s in samples:
            s["t"] -= first
        runs[size] = samples
        if [(s["frame"],s["t"]) for s in samples] != [(s["frame"],s["t"]) for s in runs[320]]:
            raise ValueError("Campioni non allineati")
        print(size,len(samples),sum(bool(s["boxes"]) for s in samples if 14000<=s["t"]<=26600),flush=True)
    frames = {s["frame"] for s in runs[320]}
    cap = cv2.VideoCapture(str(src))
    try:
        for i in range(max(frames)+1):
            if not cap.grab():
                raise ValueError(i)
            if i in frames:
                ok, image = cap.retrieve()
                if not ok or not cv2.imwrite(str(OUT/f"{i}.jpg"),image,[cv2.IMWRITE_JPEG_QUALITY,94]):
                    raise ValueError(i)
    finally:
        cap.release()
    (OUT/"rilevamenti.json").write_text(json.dumps(runs),encoding="ascii")
    subprocess.run(["node",str(BASE/"disteso_778.js")],check=True)


if __name__=="__main__":
    main()
