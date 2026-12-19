"""Controlli geometrici offline per la mappa."""
import unittest
import numpy as np
from mappa_filari import project, wgs84, latlon_to_local_xy, reconstruct


class MapTests(unittest.TestCase):
    def test_heading_wrap_and_missing_pose(self):
        gps = {t: dict(lat=45., lon=12.) for t in (0, 1)}
        imu = {0: dict(heading_deg=359), .4: dict(heading_deg=1)}
        ray = [(0, 1000, 100), (90, 2000, 100), (0, 0, 0)]
        _, _, _, hits, _, stats = project([(.2, ray), (.6, ray)], gps, imu)
        np.testing.assert_allclose(hits, [[0, 1.43], [2, .43]], atol=1e-8)
        self.assertEqual(stats, dict(rays=6, returns=4, projected=2))

    def test_geojson_order(self):
        origin = 45., 12.
        lon, lat = wgs84([-12, 31], origin)
        np.testing.assert_allclose(latlon_to_local_xy(lat, lon, *origin), [-12, 31], atol=.0001)

    def test_gap_and_variable_width(self):
        track = np.array([[x,y] for x in (0,6) for y in range(21)])
        hits = np.array([(x,y) for x in (-1.6,1.6,4.4,7.6) for y in range(21)
                         if not (x == -1.6 and y == 10) for _ in range(40)])
        lines,_ = reconstruct(track, hits, np.arange(len(hits))*.1)
        centers = [p for k,i,p in lines if k=="centri" and i==1]
        self.assertEqual(len(centers),2)
        for p in centers:
            np.testing.assert_allclose(p[:,0],0,atol=.001)
            self.assertNotIn(10,p[:,1])


if __name__ == "__main__":
    unittest.main()
