import struct
import unittest
from unittest.mock import patch

from modules.witmotion import WitMotionReader, compass_heading, decode_angles


class WitMotionTest(unittest.TestCase):
    def test_attitude_and_heading_wrap(self):
        packet = struct.pack("<BB9h", 0x55, 0x61, 0, 0, 2048, 0, 0, 0, 4096, -4096, -16384)
        self.assertEqual(decode_angles(packet), (22.5, -22.5, -90))
        with patch.dict("os.environ", WITMOTION_HEADING_SIGN="1", WITMOTION_HEADING_OFFSET_DEG="10"):
            reader = WitMotionReader()
        reader._notify(None, packet)
        sample = reader.get_data()
        self.assertEqual(compass_heading(sample, sample["last_update"]), 280)
        self.assertIsNone(compass_heading(sample, sample["last_update"] + 0.6))
        self.assertIsNone(compass_heading({**sample, "source": "WT6061"}, sample["last_update"]))
        reader._clear()
        self.assertIsNone(reader.get_data()["heading_deg"])

    def test_rejects_register_response_and_truncated_packet(self):
        self.assertIsNone(decode_angles(bytes.fromhex("5571") + bytes(18)))
        self.assertIsNone(decode_angles(bytes.fromhex("5561") + bytes(17)))
