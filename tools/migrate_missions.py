import argparse
import hashlib
import json
import os
from pathlib import Path

from modules.mission_archive import mission_body, upload_mission


def main():
    parser = argparse.ArgumentParser(description="Copia e verifica le missioni del Rover sull'HP.")
    parser.add_argument("--missions", type=Path, default=Path(os.environ.get("ROVER_MISSIONS_DIR") or "missions"))
    parser.add_argument("--move", action="store_true", help="Dopo la verifica, sposta i file fuori dall'archivio attivo.")
    args = parser.parse_args()
    directory = args.missions.resolve()
    if not directory.is_dir():
        parser.error("Cartella missioni inesistente")
    backup = directory.with_name(directory.name + "-migrate-backup")
    verified = []
    failures = 0
    paths = sorted(directory.glob("*.json"))
    for path in paths:
        try:
            if not path.is_file() or path.is_symlink() or path.stat().st_size > 5_000_000:
                raise ValueError("File non supportato")
            original = path.read_bytes()
            body = mission_body(json.loads(original.decode("utf-8-sig")))
            upload_mission(path.name, body)
            verified.append((path, hashlib.sha256(original).digest()))
            print(f"Verificata su HP: {path.name}")
        except (OSError, ValueError, RecursionError) as error:
            failures += 1
            print(f"Non migrata: {path.name} ({type(error).__name__})")

    if failures:
        print("Almeno una missione non è stata verificata. I file sul Rover restano al loro posto.")
        return 1
    if not args.move:
        print(f"{len(verified)} missioni verificate. Per spostarle dal catalogo attivo, ripeti con --move.")
        return 0
    if not verified:
        print("Nessuna missione da spostare.")
        return 0

    try:
        backup.mkdir(parents=True, exist_ok=True)
        if backup.is_symlink() or not backup.is_dir():
            raise ValueError("Cartella di ripristino non valida")
        if sorted(directory.glob("*.json")) != paths:
            raise ValueError("Il catalogo è cambiato durante la migrazione")
        for path, digest in verified:
            if path.is_symlink() or hashlib.sha256(path.read_bytes()).digest() != digest:
                raise ValueError(f"File cambiato: {path.name}")
            destination = backup / path.name
            if destination.exists() or destination.is_symlink():
                if destination.is_symlink() or not destination.is_file() or hashlib.sha256(destination.read_bytes()).digest() != digest:
                    raise ValueError(f"Backup già presente con contenuto diverso: {path.name}")
        for path, _ in verified:
            destination = backup / path.name
            if destination.exists():
                path.unlink()
            else:
                path.rename(destination)
    except (OSError, ValueError) as error:
        print(f"Spostamento interrotto: {error}")
        print(f"Le copie di ripristino eventualmente create sono in {backup}.")
        return 1
    print(f"{len(verified)} missioni rimosse dal catalogo attivo. Copie di ripristino: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
