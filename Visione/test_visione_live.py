import unittest
from unittest.mock import patch
from email.message import Message
from visione_live import Tracks, snapshot


class TestVisione(unittest.TestCase):
    def setUp(self):
        self.tracks = Tracks()
        self.a = [0, 0, 50, 90]
        self.b = [100, 0, 150, 90]

    def test_ids(self):
        first = self.tracks.update([self.a, self.b], 0)
        self.assertEqual([x["state"] for x in first], ["provvisoria"]*2)
        second = self.tracks.update([self.b, self.a], .2)
        self.assertEqual([x["state"] for x in second], ["confermata"]*2)
        self.assertEqual([(x["id"], x["box"]) for x in second], [(1,self.a),(2,self.b)])

    def test_gap(self):
        self.tracks.update([self.a], 0)
        self.assertFalse(self.tracks.update([], .2))
        for t, state in [(.4, "provvisoria"), (.6, "confermata"), (.8, "memoria"),
                         (1, "provvisoria"), (1.2, "confermata")]:
            item, = self.tracks.update([] if t == .8 else [self.a], t)
            self.assertEqual((item["id"], item["state"]), (2, state))
        self.assertFalse(self.tracks.update([], 2.21))

    def test_late(self):
        self.tracks.update([self.a], 0)
        self.assertEqual(self.tracks.update([self.a], .6)[0]["state"], "provvisoria")

    @patch("visione_live.HTTPConnection")
    def test_camera(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.headers = Message()
        response.headers["Content-Type"] = "image/jpeg"
        response.read.return_value = b"\xff\xd8abc"
        with self.assertRaises(ValueError):
            snapshot()
        connection.return_value.close.assert_called_once()
        response.status = 503
        with self.assertRaises(ValueError):
            snapshot()
