import unittest
from validita_lidar import audit, flags, supported, world, position_reader


class Validita(unittest.TestCase):
    def test_passo_e_qualita(self):
        self.assertEqual(flags([(359,256,0),(0,512,0)])[2],0)
        self.assertEqual(flags([(1,256,0)])[2],0)
        self.assertEqual(flags([(1,256,0),(2,512,0),(3,768,0)])[2],1)
        self.assertEqual(flags([(1,256,0),(7,512,0),(13,768,0)])[2],2)
        self.assertEqual(flags([(1,256,4),(7,512,4),(13,768,4)])[2],1)

    def test_riscontro(self):
        pose=position_reader(dict(fixes=[dict(t=0,xy=[45,12])],imu=[dict(t=0,heading=0)]))
        self.assertAlmostEqual(world(pose(0),0,1000)[1],1.43)
        self.assertTrue(supported((0,0),400,[(50,.17,0)]))
        for t,x in [(49,0),(341,0),(100,.19)]:
            self.assertFalse(supported((0,0),400,[(t,x,0)]))

    def test_mask(self):
        data=dict(origin=0,fixes=[dict(t=0,xy=[45,12])],imu=[dict(t=0,heading=0)],
                  times=[100,251],scans=[[[0,256],[10,1024],[20,1792]],[]])
        packets=[(0,[(0,260,90)]),(100,[(0,256,0),(10,1024,0),(20,1792,0)])]
        stamps=[]
        result,_=audit(data,packets,stamps)
        self.assertEqual(stamps,[[100,100,100],[]])
        self.assertEqual(result["masks"],{0:[[1,2],[2,2]]})
        data["imu"]=[]
        self.assertEqual(audit(data,packets)[0]["masks"],{})
        data["scans"][0]=[]
        with self.assertRaises(ValueError):
            audit(data,packets)
