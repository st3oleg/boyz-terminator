"""Importa le prove storiche a tre thread con Pose spenta, se presenti."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "risultati"


def history(path):
    runs = {}
    with path.open(encoding="utf-8-sig") as file:
        for record in csv.DictReader(file, delimiter=";"):
            if record["models"] != "yolo11n-320.onnx" or record["threads"] != "3":
                continue
            rows = runs.setdefault(record["clip"], [])
            row = {k: float(record[k].replace(",", ".")) for k in (
                "cpu_system", "cpu_process", "ram_used_mib", "ram_total_mib",
                "rss_mib", "temp_c", "cores_total", "frame", "elapsed")}
            prev = rows[-1] if rows else dict(frame=0, elapsed=0)
            seconds = row["elapsed"] - prev["elapsed"]
            frames = row["frame"] - prev["frame"]
            if seconds <= 0 or frames <= 0:
                raise ValueError("Intervallo del benchmark non valido")
            row.update(seconds=row["elapsed"], cpu_process_total_pct=row["cores_total"]*100,
                       fps=frames/seconds, latency_ms=seconds*1000/frames)
            rows.append(row)
    return runs


if __name__ == "__main__":
    src = ROOT / "benchmark_pi/20261216-210406-sample.csv"
    runs = history(src) if src.exists() else {}
    out = ROOT / "visione_live"
    out.mkdir(exist_ok=True, parents=True)
    (out / "pi.js").write_text("window.provePi=" + json.dumps(runs) + ";\n", encoding="ascii")
