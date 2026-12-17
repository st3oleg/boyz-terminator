"""Esporta sul PC i modelli 640x480 senza dipendere da PyTorch a bordo."""
import hashlib
import json
import os

os.environ["YOLO_AUTOINSTALL"] = "false"
from rilevatore import BASE, YOLO
from benchmark_pi import WEIGHTS

manifest = {}
for name in WEIGHTS:
    path = BASE / "modelli" / name
    for width,height in [(640,480),(416,320),(320,256)]:
        dest = path if width == 640 else path.with_stem(f"{path.stem}-{width}")
        if not dest.exists():
            # Ultralytics esporta accanto al file .pt. Isolare i diversi formati.
            import shutil
            source = dest.with_suffix(".pt")
            if source != path.with_suffix(".pt"):
                shutil.copyfile(path.with_suffix(".pt"), source)
            YOLO(str(source)).export(format="onnx", opset=17, imgsz=(height,width),
                                     dynamic=False, simplify=False, device="cpu")
        manifest[dest.name] = hashlib.sha256(dest.read_bytes()).hexdigest()
(BASE / "modelli/benchmark.json").write_text(json.dumps(manifest),encoding="utf8")
