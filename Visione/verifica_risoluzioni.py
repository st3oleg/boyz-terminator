"""Verifica offline sul PC, dati per la revisione delle tre risoluzioni."""
import csv
import json
from pathlib import Path
import cv2
from benchmark_pi import BASE, predictor, sources, SIZES, verify

def main():
    cv2.setNumThreads(1)
    clips = list(sources(BASE/"registrazioni"))
    manifest = json.loads((BASE/"modelli/benchmark.json").read_text())
    folder = BASE/"risultati/benchmark_pi"
    folder.mkdir(exist_ok=True,parents=True)
    for width in SIZES:
        name = "yolo11n.onnx" if width == 640 else f"yolo11n-{width}.onnx"
        fn = predictor([verify(BASE/"modelli"/name,manifest[name])],2)
        with (folder/f"persone_{width}.csv").open("w",newline="",encoding="utf8") as file:
            writer = csv.writer(file)
            writer.writerow(["clip","frame","boxes"])
            for clip,path,count in clips:
                v=cv2.VideoCapture(str(path))
                try:
                    for n in range(1,count+1):
                        ok,frame=v.read()
                        if not ok:
                            raise ValueError(f"{path} frame {n}")
                        _,boxes=fn(frame)
                        writer.writerow([clip,n,json.dumps(boxes)])
                finally:
                    v.release()
                print(width,clip,count,flush=True)

if __name__=="__main__":
    main()
