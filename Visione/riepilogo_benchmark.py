"""Esporta un CSV per campioni e uno per i risultati del benchmark del Pi."""
import csv
import json
from pathlib import Path
import argparse


def leggi(log):
    rows = {"sample": [], "result": []}
    mode = None
    for line in log.read_text(encoding="utf-8").splitlines():
        if not line.startswith('{"event":'):
            continue
        data = json.loads(line)
        event = data.pop("event")
        if event == "baseline":
            mode = dict(models=" + ".join(data["models"]), threads=data["threads"],
                        width=data.get("width",640),height=data.get("height",480),
                        conditional=data.get("conditional",False),
                        pose_every=data.get("pose_every", int(len(data["models"]) == 2)),
                        affinity=data.get("affinity"))
            cores = data["cores"]
            ram = data.get("total_mib")
        if event in rows and mode:
            row = {**mode, **data}
            row["cpu_total_percent"] = 100
            row["cpu_process_cores"] = round(data["cpu_process"]/100,3)
            row["cores_total"] = cores
            if ram:
                row["ram_used_mib"] = ram - data["available_mib" if event == "sample" else "min_available_mib"]
                row["ram_total_mib"] = ram
            rows[event].append(row)
    return rows


def rapporto(log, results):
    def it(value, digits=1):
        return f"{value:.{digits}f}".replace(".", ",")

    phase72 = any(r["affinity"] for r in results)
    lines = [
        "# Raspberry Pi 4 - Fase 7.2, frequenza di Pose" if phase72 else "# Raspberry Pi 4 · Confronto delle risoluzioni",
        "",
        "YOLO11n a ogni immagine. YOLO11n Pose parte solo se la confidenza di almeno una persona raggiunge il 50%. "
        "La prova usa i primi fotogrammi indicati nella colonna Pose per ciascun MKV. "
        "Le riprese sono le stesse sul PC e sul Rover, verificate con SHA-256.",
        "",
        "| Ingresso | Thread | Video | FPS | Pose / frame | P95 ms | CPU media / totale | CPU processo / core | RAM sistema / totale MiB | RAM processo / totale MiB | °C max |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    if phase72:
        lines[2] = (
            "Primi fotogrammi di ciascun MKV verificato con SHA-256. Rilevamento sempre attivo. "
            "Pose parte sul primo frame con una persona al 50% o oltre, poi ogni N frame con presenza continua. "
            "La colonna oltre 200 ms conta le elaborazioni che superano il tempo disponibile a 5 FPS. "
            "La prova misura la velocit\u00e0 massima offline, senza attese tra fotogrammi.")
        lines[-2] += " Pose ogni N | Oltre 200 ms | Max ms |"
        lines[-1] += "---:|---:|---:|"
    for row in sorted(results, key=lambda r:(-r["width"],r["threads"],r["clip"].startswith("Filare"))):
        ram = row["total_mib"]
        clip = "Filare 1" if row["clip"].startswith("Filare") else "Persona"
        lines.append(
            f"| {row['width']}×{row['height']} | {row['threads']} | {clip} | {it(row['fps'],3)} "
            f"| {row['pose_calls']} / {row['frames']} | {it(row['p95_ms'])} "
            f"| {it(row['cpu_system_mean'])}% / 100% | {it(row['cpu_process_cores'],2)} / {row['cores']} "
            f"| {row['ram_used_mib']} / {ram} | {it(row['rss_peak_sampled_mib'])} / {ram} "
            f"| {it(row['temp_max_c'])} |")
        if phase72:
            lines[-1] += (f" {row['pose_every'] or 'off'} | {row['over_200_ms']} / {row['frames']} "
                          f"| {it(row['max_ms'])} |")
    lines += [
        "",
        "La CPU del processo è espressa in core equivalenti medi. I thread non riservano core esclusivi. "
        "La RAM di sistema è il totale meno la memoria disponibile minima. Include il processo. "
        "La RAM del processo è il massimo RSS campionato. I picchi non sono necessariamente simultanei.",
        "",
        "P95 indica il tempo per fotogramma al 95° percentile. Le misure includono lettura, adattamento senza distorsione, "
        "inferenza e selezione dei riquadri. Non includono il browser, la classificazione geometrica della postura, il tracking o la rete. "
        "Le temperature iniziali cambiano tra le prove e i modelli restano caricati anche quando Pose non viene eseguito.",
        "",
        f"[Riepiloghi CSV]({log.stem}-result.csv) · [Campioni CSV]({log.stem}-sample.csv) · [Log]({log.name})"
    ]
    log.with_suffix(".md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def esporta(log):
    rows = leggi(log)
    phase72 = any(r["affinity"] for r in rows["result"])
    expected = 8 if phase72 else 10 if any(r["conditional"] for r in rows["result"]) else 4
    if len(rows["result"]) != expected:
        raise ValueError(f"Prova incompleta: servono {expected} riepiloghi")
    if phase72:
        pairs = {(r["clip"],r["pose_every"]) for r in rows["result"]}
        clips = {name for name,_ in pairs}
        if len(clips)!=2 or pairs != {(name,n) for name in clips for n in range(4)}:
            raise ValueError("Mancano combinazioni video e frequenza Pose")
    if expected in (8,10):
        rapporto(log, rows["result"])
    for key, group in rows.items():
        dest = log.with_name(log.stem + "-" + key + ".csv")
        with dest.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=group[0].keys(), delimiter=";")
            writer.writeheader()
            for row in group:
                writer.writerow({k: str(v).replace(".",",") if isinstance(v,float) else v
                                 for k,v in row.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log",type=Path)
    esporta(parser.parse_args().log)
