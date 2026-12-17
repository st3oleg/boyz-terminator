"""Avvio da Windows. OpenSSH gestisce direttamente la richiesta di password."""
import argparse
from datetime import datetime
import json
import subprocess
import sys
import tarfile
from benchmark_pi import BASE, WEIGHTS

REMOTE = """set -eu
exec 2>&1
umask 077
root="$HOME/.local/share/terminator-vision-bench"
mkdir -p "$root"
cd "$root"
echo "Hardware: $(tr -d '\\000' </proc/device-tree/model) $(uname -m)"
grep -aq "Raspberry Pi 4" /proc/device-tree/model || { echo "Hardware inatteso"; exit 1; }
python3 --version
free -m
df -h .
findmnt -no FSTYPE,OPTIONS / | cut -c1-400
findmnt -rn -t tmpfs -o TARGET,SIZE,USED | grep -E 'overlay|root' || true
findmnt -T "$HOME/Documents/missions/media" -no TARGET,SOURCE,FSTYPE || true
grep -E 'MemTotal|MemAvailable|Shmem:|SwapTotal' /proc/meminfo
du -sh .
cat /sys/class/thermal/thermal_zone0/temp
systemctl is-active terminator-rover.service || true
tar -xf -
python3 -c 'from benchmark_pi import sources, Path; print(list(sources(Path.home()/"Documents/missions/media")))'
if [ ! -x env/bin/python ]; then
    test "$(df -Pk . | awk 'NR==2 {print $4}')" -gt 600000 || { echo "Spazio insufficiente per ambiente isolato"; exit 1; }
    python3 -m venv env
fi
if ! env/bin/python -c 'import importlib.util as u; assert all(u.find_spec(n) for n in ("onnxruntime","cv2","numpy","psutil"))' 2>/dev/null; then
    env/bin/python -m pip install --only-binary=:all: --disable-pip-version-check --no-cache-dir --progress-bar off --index-url https://pypi.org/simple onnxruntime opencv-python-headless numpy psutil
fi
nice -n 10 env/bin/python -u benchmark_pi.py --limit LIMIT --threads 2
nice -n 10 env/bin/python -u benchmark_pi.py --limit LIMIT --threads 2 --pose
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=120)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--fase72", action="store_true")
    modes.add_argument("--matrix", action="store_true")
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("Limite negativo")
    folder = BASE / "risultati" / "benchmark_pi"
    folder.mkdir(exist_ok=True, parents=True)
    log = folder / (datetime.now().strftime("%Y%m%d-%H%M%S") + ".log")
    print("Rover fermo. Inserire la password solo nella richiesta OpenSSH.",flush=True)
    print("Log:", log,flush=True)
    remote = REMOTE
    names = list(WEIGHTS)
    if args.fase72:
        names = [n.replace(".onnx","-320.onnx") for n in WEIGHTS]
        remote = REMOTE.split("nice -n 10")[0]
        for stride in (1,2,3,0):
            options = f" --conditional --pose-every {stride}" if stride else ""
            remote += f"nice -n 10 env/bin/python -u benchmark_pi.py --limit LIMIT --width 320 --threads 3 --pin{options}\n"
    if args.matrix:
        names += [n.replace(".onnx",f"-{width}.onnx") for width in (416,320) for n in WEIGHTS]
        remote = REMOTE.split("nice -n 10")[0]
        for width, threads in [(640,3),(640,2),(416,2),(320,2),(416,3)]:
            remote += f"nice -n 10 env/bin/python -u benchmark_pi.py --limit LIMIT --width {width} --threads {threads} --conditional\n"
    manifest = json.loads((BASE/"modelli/benchmark.json").read_text())
    checks = "".join(f'if test -f modelli/{n}; then sha256sum modelli/{n}; fi\n' for n in names)
    remote = remote.replace("tar -xf -", checks + "echo TRANSFER_READY\ntar -xf -")
    cmd = ["ssh.exe","-T","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=12",
           "Terminator-Tailscale", remote.replace("LIMIT",str(args.limit))]
    with log.open("x", encoding="utf-8") as file, subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        for line in proc.stdout:
            message = line.decode("utf8",errors="replace").strip()
            if message == "TRANSFER_READY":
                break
            print(message, flush=True)
            print(message, file=file, flush=True)
            names = [n for n in names if message != f"{manifest[n]}  modelli/{n}"]
        else:
            return proc.wait() or 1
        print("Modelli da inviare:", names, flush=True)
        try:
            with proc.stdin, tarfile.open(fileobj=proc.stdin,mode="w|") as archive:
                for name in ["benchmark_pi.py", "modelli/benchmark.json", *["modelli/"+n for n in names]]:
                    archive.add(BASE/name,arcname=name)
        except BrokenPipeError:
            print("Invio non completato. Verificare il messaggio SSH.")
        for line in proc.stdout:
            text = line.decode("utf8",errors="replace").rstrip()
            print(text, flush=True)
            print(text, file=file, flush=True)
        return proc.wait()


if __name__ == "__main__":
    sys.exit(main())
