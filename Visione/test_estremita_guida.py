"""Prove geometriche senza registrazioni e senza hardware."""
import unittest

from estremita_guida import Endpoints, local, world


def lane(left, right):
    return dict(angle=0, quality="buono", offset=0, left=1.5, right=1.5,
                spans=((-3, left), (-3, right)))


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.model = Endpoints()
        for i in range(3):
            self.model.update(i*.2, (0, 0), 0, lane(3, 3))

    def approach(self):
        for i in range(3):
            self.model.update(1+i*.2, (0, 2), 0, lane(1, 1))

    def test_isolated_return_and_long_wait(self):
        self.model.update(.6, (0, 1), 0, lane(2, 4.2))
        self.approach()
        for t in range(2, 15):
            self.model.update(t, (0, 3.4), 0, {"error": "gap"})
            self.assertFalse(self.model.visible)
        self.model.update(15, (0, 3.6), 0, {"error": "gap"})
        pair = self.model.visible
        self.assertEqual(pair, ((-1.5, 3), (1.5, 3)))
        for yaw in range(0, 181, 30):
            pos = world((0, 4), yaw, 0, .43)
            self.model.update(16+yaw/30, pos, yaw, {"error": "gap"})
            self.assertEqual(self.model.visible, pair)
        self.assertAlmostEqual(local(pos, 180, pair[0])[1], .57)
        for i in range(3):
            self.model.update(23+i*.2, (3, 4), 180, lane(4, 4))
        self.assertFalse(self.model.visible)

    def test_confirmed_extension_revokes_pair(self):
        self.approach()
        self.assertTrue(self.model.confirmed)
        for t in (1.6, 1.8):
            self.model.update(t, (0, 2), 0, lane(1, 3))
        self.model.update(2, (0, 4), 0, {"error": "gap"})
        self.assertFalse(self.model.visible)

    def test_rotation_alone_creates_no_pair(self):
        self.model.update(1, (0, 2), 0, lane(1, 1))
        self.model.update(1.2, (0, 2), 0, lane(1, 1))
        self.model.update(2, (0, 4), 90, {"error": "gap"})
        self.assertFalse(self.model.visible)


if __name__ == "__main__":
    unittest.main()
