"""Offline rejection checks. No temporary files, guest or launcher."""
import json
import unittest
from unittest.mock import Mock, patch

import review


def clock(phase, cpu, render):
    return 'HELWORKS_DC_CLOCKS '+json.dumps(dict(phase=phase,sh4=800,pvr=800,cpu=cpu,render=render))


class TrialReview(unittest.TestCase):
    def setUp(self):
        self.rows=[clock('config',[0]*3,[0]*3),clock('cpu',[1,8,1],[0]*3),
                   clock('render',[1,8,1],[1,1500000,187500])]

    def check(self,ram=16):
        p=Mock()
        p.read_text.return_value='\n'.join(self.rows)
        return review.telemetry(p,800,800,ram,False)

    def test_debits(self):
        self.assertEqual(self.check()['cpu'],[1,8,1])
        self.rows[-1]=clock('render',[1,8,1],[1,1500000,1500000])
        with self.assertRaises(ValueError): self.check()

    def test_wrong_cpu(self):
        self.rows[1]=clock('cpu',[1,8,8],[0]*3)
        with self.assertRaises(ValueError): self.check()

    def test_missing_activation(self):
        with self.assertRaises(ValueError): self.check(256)

    def test_repeat_is_fresh(self):
        with patch.object(review,'audit',return_value=('same',{},{})):
            with self.assertRaisesRegex(ValueError,'reused launch'): review.review(None,['Stock'])

    def test_repeat_diff(self):
        with patch.object(review,'audit',side_effect=[('x',{'trace':1},{}),('y',{'trace':2},{})]):
            with self.assertRaisesRegex(ValueError,'mismatch'): review.review(None,['Stock'])


if __name__=='__main__':
    unittest.main()
