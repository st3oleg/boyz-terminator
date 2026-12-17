"""Simulated straight rows, headland and return. No serial or GPIO access."""
import math
import unittest

from modules.lane_memory import LaneMemory, local, world
from modules.lidar_lane import estimate_lane
from modules.pure_pursuit import EARTH_RADIUS_M
from modules.witmotion import SOURCE


def lane(end):
    points = []
    for x in (-1.5, 1.5):
        for y in (-3, -2, -1, 0, end/2, end):
            points.append((math.degrees(math.atan2(x, y)), math.hypot(x, y)*1000, 100, 5))
    return estimate_lane(dict(age_ms=5, rays=400, points=points))


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.memory = LaneMemory()
        self.now = 100

    def observe(self, north, end=None, heading=0, east=0, age=0, imu_age=0, status="FIX"):
        self.now += .2
        gps = dict(lat=45+math.degrees(north/EARTH_RADIUS_M),
                   lon=12+math.degrees(east/EARTH_RADIUS_M/math.cos(math.pi/4)),
                   rtk_status=status, last_update=self.now-age)
        imu = dict(source=SOURCE, heading_deg=heading, last_update=self.now-imu_age)
        v = lane(end) if end is not None else {"error": "Filari insufficienti"}
        return self.memory.observe(gps, imu, v, self.now)

    def approach(self):
        for _ in range(3):
            self.observe(0, 4)
        self.observe(1, 3)
        for n in (2.4, 2.6, 2.8):
            view = self.observe(n, 4-n)
        self.assertTrue(view["approach"])
        self.assertFalse(view["ends"])

    def test_turn_and_return(self):
        self.approach()
        # Keep the LiDAR at the row tips while the antenna rotates behind it.
        view = self.observe(4.43, heading=90, east=-.43)
        self.assertTrue(view["turning"])
        self.assertGreaterEqual(len(view["lines"]), 2)
        self.assertAlmostEqual(view["ends"][0][0], 0, places=4)
        self.assertAlmostEqual(view["ends"][0][1], -1.5, places=4)
        self.assertAlmostEqual(view["ends"][1][1], 1.5, places=4)
        for _ in range(3):
            view = self.observe(3, 4, heading=180, east=3)
        self.assertFalse(view["turning"])
        self.assertEqual(len(view["ends"]), 2)
        self.assertGreaterEqual(len(view["lines"]), 4)

    def test_pivot_around_chassis_preserves_world_coordinates(self):
        self.approach()
        # Fixed chassis centre at (0, 4.05). The antenna is 5 cm behind it,
        # the LiDAR 38 cm ahead. The tips are at (+/-1.5, 4.43).
        for heading in (45, 90, 180, 270, 359, 0):
            with self.subTest(heading=heading):
                east, north = math.sin(math.radians(heading)), math.cos(math.radians(heading))
                view = self.observe(4.05-.05*north, heading=heading, east=-.05*east)
                self.assertEqual(len(view["ends"]), 2)
                self.assertGreaterEqual(len(view["lines"]), 2)
                for tips in (view["ends"], [line[1] for line in view["lines"][-2:]]):
                    for (right, forward), expected in zip(tips, (-1.5, 1.5)):
                        self.assertAlmostEqual(right*north+(forward+.38)*east, expected, places=5)
                        self.assertAlmostEqual(4.05-right*east+(forward+.38)*north, 4.43, places=5)

    def test_no_new_fix_or_heading_no_projection(self):
        self.approach()
        for bad in (dict(age=2), dict(imu_age=1), dict(status="FLOAT")):
            view = self.observe(3, **bad)
            self.assertIn("error", view)
            self.assertNotIn("lines", view)
        self.assertTrue(self.observe(3)["lines"])
        self.now += 121
        self.assertEqual(self.observe(3)["lines"], [])

    def test_gap_and_turn_do_not_create_endpoints(self):
        for _ in range(3):
            self.observe(0, 5)
        for _ in range(4):
            self.assertFalse(self.observe(2, 1)["approach"])
        self.assertFalse(self.observe(2)["ends"])
        self.assertFalse(self.observe(2, heading=90)["ends"])

    def test_slow_travel_keeps_previous_sections(self):
        for i in range(50):
            self.observe(i/5, 4)
        view = self.observe(10, heading=90)
        self.assertGreaterEqual(len(view["lines"]), 8)
        self.assertGreater(max(p[0] for line in view["lines"] for p in line), 10)

    def test_straight_exit_and_rejection_of_continuation(self):
        self.approach()
        self.assertEqual(len(self.observe(4.6)["ends"]), 2)
        self.setUp()
        self.approach()
        self.assertFalse(self.observe(3, 4)["approach"])
        self.assertFalse(self.observe(3, heading=90)["ends"])

    def test_coordinate_round_trip(self):
        for angle in (0, 45, 90, 180, 270, 359):
            origin = 2, -3
            x, y = local(origin, angle, world(origin, angle, -1, 4))
            self.assertAlmostEqual(x, -1)
            self.assertAlmostEqual(y, 4)
