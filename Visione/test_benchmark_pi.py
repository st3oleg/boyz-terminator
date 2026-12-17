"""Controlli del benchmark senza rete, camere o Raspberry."""
import unittest
from unittest.mock import patch
import numpy as np
from benchmark_pi import predictor


class Session:
    def __init__(self, path, *args, **kwargs):
        self.pose = "pose" in path
        self.shape = [1,3,320,416]
        self.calls = 0

    def get_inputs(self):
        return [self]

    def run(self, outputs, inputs):
        self.calls += 1
        self.blob = inputs["images"]
        row = np.zeros((1,56 if self.pose else 84,1), dtype=np.float32)
        row[0,:4,0] = [208,160,130,130]
        row[0,4+self.label,0] = self.score
        return [row]

    label = 0
    score = 0.9


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.det, self.pose = Session("detect"), Session("pose")
        with patch("onnxruntime.InferenceSession", side_effect=[self.det,self.pose]):
            self.predict = predictor(["detect","pose"],3,True)
        self.frame = np.zeros((480,640,3),dtype=np.uint8)

    def test_solo_persona_sopra_soglia(self):
        self.det.score = .49
        self.predict(self.frame)
        self.det.score = .9
        self.det.label = 2
        self.predict(self.frame)
        self.assertEqual(self.pose.calls,0)
        self.det.label = 0
        self.det.score = .5
        counts,boxes = self.predict(self.frame)
        self.assertEqual(self.pose.calls,1)
        self.assertEqual(counts,[1,1])
        self.assertEqual(boxes,[[220,140,420,340]])

    def test_cadenza(self):
        for step in (1,2,3):
            with patch("onnxruntime.InferenceSession", side_effect=[self.det,self.pose]):
                predict = predictor(["detect","pose"],3,True,step)
            def ran():
                return len(predict(self.frame)[0]) == 2
            self.assertEqual([ran() for _ in range(7)], [i % step == 0 for i in range(7)])
            self.det.score = .4
            self.assertFalse(ran())
            self.det.score = .9
            self.assertTrue(ran())
            predict.reset()
            self.assertTrue(ran())

    def test_campo_visivo_320(self):
        self.det.shape = self.pose.shape = [1,3,256,320]
        with patch("onnxruntime.InferenceSession", side_effect=[self.det,self.pose]):
            predict = predictor(["detect","pose"],3,True,3)
        # Angoli distinti, visibili anche dopo il ridimensionamento.
        for i, (y, x) in enumerate([(0,0),(0,638),(478,0),(478,638)],1):
            self.frame[y:y+2,x:x+2] = 50*i
        predict(self.frame)
        image = self.det.blob[0,0]
        self.assertEqual(image.shape,(256,320))
        self.assertTrue(np.allclose(image[[8,8,247,247],[0,319,0,319]], np.arange(1,5)*50/255))
        self.assertTrue(np.allclose(image[:8],114/255))
        self.assertTrue(np.allclose(image[-8:],114/255))

    def test_proporzioni(self):
        self.predict(self.frame)
        image = self.det.blob
        self.assertEqual(image.shape,(1,3,320,416))
        self.assertTrue(np.allclose(image[:,:,:4],114/255))
        self.assertTrue(np.allclose(image[:,:,4:-4],0))
        self.assertTrue(np.allclose(image[:,:,-4:],114/255))


if __name__ == "__main__":
    unittest.main()
