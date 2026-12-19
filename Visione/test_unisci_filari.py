"""Fusione dei passaggi, senza accesso al Rover."""
import unittest
import numpy as np
from unisci_filari import passages


class MergeTests(unittest.TestCase):
    def test_pause_and_revisit(self):
        items = [dict(track=[[0,1],[0,2]]),dict(track=[[0,2],[0,25]]),
                 dict(track=[[0,24],[0,1]])]
        votes = passages(items,np.zeros(2),[(0,.2),(1,.4),(2,.6)])
        np.testing.assert_allclose(votes,[.3,.6])

    def test_passage_without_detection(self):
        items = [dict(track=[[0,1]]),dict(track=[[0,23]]),dict(track=[[0,1]])]
        votes = passages(items,np.zeros(2),[(0,[1,2]),(2,[1,2])])
        self.assertEqual(len(votes),2)
        self.assertFalse(len(passages(items,np.zeros(2),[])))
