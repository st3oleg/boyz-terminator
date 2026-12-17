"""Write a bounded stream of replay diagnostics outside the control loop."""

import asyncio
from datetime import datetime, timezone
import json
import time
from uuid import uuid4


class ReplayLog:
    def __init__(self, directory, **start):
        created = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.path = directory / f"replay_{created}_{uuid4().hex[:8]}.jsonl"
        self.queue = asyncio.Queue(maxsize=256)
        self.dropped = 0
        self.failed = False
        self.sample("start", **start)
        self.task = asyncio.create_task(self._write())

    def sample(self, event, **data):
        try:
            self.queue.put_nowait({"event": event, "timestamp": time.time(), **data})
        except asyncio.QueueFull:
            self.dropped += 1

    def finish(self, **data):
        if self.queue.full():
            self.queue.get_nowait()
            self.dropped += 1
        self.sample("stop", dropped=self.dropped, **data)

    def _append(self, rows):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as file:
            for row in rows:
                file.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    async def _write(self):
        try:
            while True:
                rows = [await self.queue.get()]
                while len(rows) < 32 and not self.queue.empty():
                    rows.append(self.queue.get_nowait())
                await asyncio.to_thread(self._append, rows)
                if rows[0]["event"] == "start":
                    print(f"[REPLAY] Log corsa: {self.path}", flush=True)
                if rows[-1]["event"] == "stop":
                    return
        except (OSError, ValueError, TypeError) as exc:
            self.failed = True
            print(f"[REPLAY] Scrittura log corsa non riuscita: {exc}", flush=True)
