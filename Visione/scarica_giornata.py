"""Copia verificata delle registrazioni da ~/Documents/missions via SSH."""
import argparse
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid


REMOTE = """
import datetime, hashlib, json, os, sys
from pathlib import Path
from zoneinfo import ZoneInfo

root = Path.home() / "Documents/missions"
os.chdir(root)
zone = ZoneInfo("Europe/Rome")
known = set(known)
out = sys.stdout.buffer
def send(*args):
    out.write(json.dumps(args).encode()+b'\\n')
    out.flush()

def files(folder, pattern):
    if folder.is_symlink():
        return []
    return sorted(p for p in folder.glob(pattern) if not p.is_symlink() and p.is_file())

def today(p):
    return day in p.name or datetime.datetime.fromtimestamp(p.stat().st_mtime, zone).date().isoformat() == day

items = [p for p in files(Path('.'), '*.json') if today(p)]
ids = {p.stem.split('_')[-1] for p in items}
items.extend(p for p in files(Path('scostamenti'), '*') if today(p))
media = Path('media')
if media.is_dir() and not media.is_symlink():
    for folder in sorted(media.iterdir()):
        if folder.name.lower() == 'zzzzzzzz' or folder.is_symlink() or not folder.is_dir():
            continue
        group = files(folder, '*')
        if folder.name in ids or any(today(p) for p in group):
            items.extend(group)
send('total', len(items))
for p in items:
    before = p.stat()
    with p.open('rb') as f:
        digest = hashlib.sha256()
        while chunk := f.read(1024*1024):
            digest.update(chunk)
    key = digest.hexdigest()
    if key in known:
        send('skip', str(p), key)
        continue
    send('file', str(p), key, before.st_size)
    with p.open('rb') as f:
        left = before.st_size
        while left:
            data = f.read(min(left, 1024*1024))
            if not data:
                raise RuntimeError('File modificato durante la copia')
            out.write(data)
            left -= len(data)
    if before.st_mtime_ns != p.stat().st_mtime_ns:
        raise RuntimeError('Registrazione ancora in scrittura, ripetere a corsa finita')
    known.add(key)
send('end')
"""


def inventory(root):
    known = set()
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d.lower() != 'zzzzzzzz' and not (Path(folder)/d).is_junction()]
        for name in names:
            path = Path(folder)/name
            if path.is_symlink() or path.suffix.lower() not in {'.json','.jsonl','.csv','.gz','.mkv','.mp4'}:
                continue
            with path.open('rb') as stream:
                known.add(hashlib.file_digest(stream, 'sha256').hexdigest())
    return known


def receive(stream, dest, known):
    def message():
        line = stream.readline(16384)
        if not line:
            raise RuntimeError('Connessione interrotta o SSH non disponibile')
        return json.loads(line)

    tag, count = message()
    if tag != 'total' or not count:
        raise RuntimeError('Nessuna registrazione trovata per la data richiesta')
    skipped = 0
    for i in range(1, count+1):
        op, name, key, *sizes = message()
        if op == 'skip' and key in known:
            skipped += 1
            continue
        path = dest / name
        if (op != 'file' or not path.resolve().is_relative_to(dest.resolve())
                or ':' in name or 'zzzzzzzz' in (s.lower() for s in Path(name).parts)):
            raise RuntimeError('Percorso inatteso')
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            path = path.with_name(key[:12]+'_'+path.name)
        tmp = path.with_name(uuid.uuid4().hex+'.part')
        size, = sizes
        print(f'[{i}/{count}] {name} ({size/1048576:.1f} MiB)', flush=True)
        with tmp.open('xb') as f:
            left = size
            while left:
                chunk = stream.read(min(left, 1024*1024))
                if not chunk:
                    raise RuntimeError('Trasferimento interrotto')
                f.write(chunk)
                left -= len(chunk)
                print(f'  {(size-left)/1048576:.1f} MiB', end='\r', flush=True)
        with tmp.open('rb') as f:
            if hashlib.file_digest(f, 'sha256').hexdigest() != key:
                raise RuntimeError('Verifica SHA-256 fallita per '+name)
        if path.exists():
            raise RuntimeError('File locale gia presente: '+str(path))
        tmp.rename(path)
        known.add(key)
        print('  SHA-256 OK         ')
    if message() != ['end']:
        raise RuntimeError('Trasferimento incompleto')
    return count-skipped, skipped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('giorno', type=datetime.date.fromisoformat)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent / 'registrazioni'
    dest = root / ('Download_Rover_'+args.giorno.strftime('%d-%m-%y'))
    if dest.is_symlink() or dest.is_junction():
        raise RuntimeError('Cartella di destinazione non valida')
    print('Verifica SHA-256 dei file gia presenti sul PC...', flush=True)
    known = inventory(root)
    source = f'day={args.giorno.isoformat()!r}\nknown={sorted(known)!r}\n'+REMOTE
    payload = base64.b64encode(source.encode()).decode()
    command = f'''python3 -c "import base64;exec(base64.b64decode('{payload}'))"'''
    with subprocess.Popen(['ssh.exe','-T','Terminator-Tailscale',command], stdout=subprocess.PIPE) as proc:
        copied, skipped = receive(proc.stdout, dest, known)
        if proc.wait():
            raise RuntimeError('SSH terminato con errore')
    print(f'Completato. Nuovi file verificati: {copied}. Gia presenti: {skipped}.')
    print(dest)


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        sys.exit(f'Copia non completata. {error}')
