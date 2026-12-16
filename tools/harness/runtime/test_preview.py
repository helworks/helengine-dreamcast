"""Offline guard tests against a small synthetic edit and optional real rapid ELFs."""
from pathlib import Path
import os
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[4]/'builds/helengine-dc'
with patch.dict(os.environ, HELWORKS_DC_BASE=str(ROOT/'runtime-20261216')):
    from preview import changes,layout,LAYOUTS,sha,NAME


class EditTests(unittest.TestCase):
    def test_guards(self):
        ref=bytes(2929836)
        patched=bytearray(ref)
        patched[0xce411]=1
        patched[0x217208]=5
        with patch.dict(LAYOUTS,{1248:sha(ref)},clear=True):
            self.assertEqual(layout(patched),1248)
            self.assertEqual(changes(ref,patched,1248),
                             [(0xde310,b'\0\0',b'\0\1'),(0x227a88,b'\0\0',b'\5\0')])
            patched[0xce410:0xce510]=b'X'*256
            self.assertIsNone(changes(ref,patched,1248))
            patched[0x100]=3
            self.assertIsNone(layout(patched))
            self.assertIsNone(changes(ref,patched,1248))
            self.assertIsNone(layout(patched[:-1]))

    def test_control_files(self):
        root=ROOT/'code-iteration-20261216/rapid-01'
        if not root.exists():
            self.skipTest('optional local controls absent')
        a,b,double=[(root/n/NAME).read_bytes() for n in ('00','01','02')]
        self.assertEqual(layout(a),1248)
        self.assertEqual(layout(b),1248)
        self.assertEqual(sum(len(data) for _,_,data in changes(a,b,1248)),4)
        self.assertIsNone(layout(double))


if __name__=='__main__':
    unittest.main()
