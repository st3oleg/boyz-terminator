import json
from pathlib import Path
import tempfile
import unittest

from modules.replay_log import ReplayLog


class ReplayLogTest(unittest.IsolatedAsyncioTestCase):
    async def test_writes_separate_run_with_position_pwm_and_stop(self):
        with tempfile.TemporaryDirectory() as directory:
            log = ReplayLog(Path(directory), mission="Ovale", resumed=False)
            log.sample("sample", lat=45.0, lon=12.0, pwm=(20, 50))
            log.finish(reason="Rover fermo", last_pwm=(20, 50))
            await log.task
            rows = [json.loads(row) for row in log.path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([row["event"] for row in rows], ["start", "sample", "stop"])
            self.assertEqual(rows[1]["pwm"], [20, 50])
            self.assertEqual(rows[2]["reason"], "Rover fermo")
