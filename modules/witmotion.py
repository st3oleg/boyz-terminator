"""Read the latest WT9011DCL sample published by the local collector."""

import json
import math
import os
import time
from pathlib import Path

ADDRESS = "FC:5B:C2:31:D2:6D"
MAX_AGE_S = 0.5
SAMPLE_PATH = Path("/run/terminator-witmotion/sample.json")
SOURCE = "WT9011DCL"


def compass_heading(data, now, *, max_age_s=MAX_AGE_S):
    heading = data.get("heading_deg")
    stamp = data.get("last_update", 0)
    if (data.get("source") == SOURCE and isinstance(heading, (int, float))
            and 0 <= heading < 360 and 0 <= now - stamp <= max_age_s):
        return heading
    return None


class WitMotionReader:
    def __init__(self, path=SAMPLE_PATH):
        self.path = path
        try:
            self.sign = int(os.environ.get("WITMOTION_HEADING_SIGN", "0"))
            self.offset = float(os.environ.get("WITMOTION_HEADING_OFFSET_DEG", "nan"))
        except ValueError:
            self.sign, self.offset = 0, math.nan
        self.calibrated = self.sign in (-1, 1) and math.isfinite(self.offset)

    def get_data(self):
        data = dict(source=SOURCE, roll=None, pitch=None, yaw=None, heading_deg=None, last_update=0)
        try:
            with self.path.open(encoding="utf-8") as file:
                sample = json.load(file)
            if sample["source"] != SOURCE:
                return data
            stamp = sample["last_update"]
            received_at = sample["received_monotonic"]
            angles = tuple(sample[axis] for axis in ("roll", "pitch", "yaw"))
            if not all(type(value) in (int, float) for value in (stamp, received_at, *angles)):
                return data
            if (not 0 <= time.time() - stamp <= MAX_AGE_S
                    or not 0 <= time.monotonic() - received_at <= MAX_AGE_S
                    or not all(-180 <= angle <= 180 for angle in angles)):
                return data
        except (OSError, ValueError, TypeError, KeyError, OverflowError):
            return data
        roll, pitch, yaw = angles
        data.update(roll=roll, pitch=pitch, yaw=yaw, last_update=stamp)
        if self.calibrated:
            data["heading_deg"] = (self.sign * yaw + self.offset) % 360
        return data


if __name__ == "__main__":
    reader = WitMotionReader()
    print(f"Test campioni WT9011DCL da {reader.path} (Ctrl+C per uscire)", flush=True)
    last_stamp = None
    try:
        while True:
            data = reader.get_data()
            if data["last_update"] != last_stamp:
                print(data, flush=True)
                last_stamp = data["last_update"]
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
