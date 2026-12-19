import unittest
import numpy as np
from pali_testate import detect, objects


class TurnTests(unittest.TestCase):
    def setUp(self):
        self.times = np.arange(120)*.1
        self.points = np.zeros((120,2))
        angle = np.radians(np.linspace(155,205,120))
        self.starts = 4*np.column_stack((np.cos(angle),np.sin(angle)))

    def test_wrap_and_single_view(self):
        self.assertEqual(len(objects(self.points,self.starts,self.times)),1)
        self.assertFalse(objects(self.points,self.starts*0+[0,3],self.times))
        self.assertFalse(objects(self.points,self.starts,self.times*0))

    def test_irregular_gaps_and_time_mask(self):
        pts = np.vstack([self.points+[0,d] for d in (0,2.4,5.1,8)])
        starts = np.vstack([self.starts+[0,d] for d in (0,2.4,5.1,8)])
        args = (dict(basis=np.eye(2)),[("testate",1,[[0,0]]),("testate",1,[[0,80]])],
                pts,np.tile(self.times,4),starts)
        found = list(detect(*args,[(0,12)]))
        self.assertEqual(sorted(p[1] for _,p,_ in found),[0,2.4,5.1])
        self.assertEqual(sum(d["terminale"] for _,_,d in found),1)
        self.assertFalse(list(detect(*args,[(20,30)])))
