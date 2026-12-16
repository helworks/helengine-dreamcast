"""Host tests for unity isolation and Dreamcast runtime verification."""
import struct
import unittest
from unittest.mock import patch

import dc_native as dc


class NativeTests(unittest.TestCase):
    def test_keep_each_implementation_once(self):
        files = [b'Core', b'HarnessSceneComponent', b'GeneratedRuntimeHarnessSceneComponentDeserializer',
                 b'HarnessState', b'Entity']
        rows = [b'#include "'+name+b'.cpp"\r\n' for name in files]
        engine, gameplay = dc.split(b''.join(rows))
        self.assertEqual(engine, rows[0]+rows[4])
        self.assertEqual(gameplay, b''.join(rows[1:4]))
        for invalid in (rows+rows[1:2], rows[:3]+rows[4:]):
            with self.assertRaises(ValueError):
                dc.split(b''.join(invalid))

    def test_sh_load(self):
        data = bytearray(96)
        data[:7] = b'\x7fELF\x01\x01\x01'
        struct.pack_into('<HHIII', data, 16, 2,42,1,0x8c010000,52)
        struct.pack_into('<HH', data, 42, 32,1)
        struct.pack_into('<8I', data, 52, 1,84,0x8c010000,0x8c010000,12,20,5,4)
        class Image:
            def read_bytes(self):
                return data
        elf = Image()
        first = dc.loads(elf)
        data[90] ^= 1
        self.assertNotEqual(first, dc.loads(elf))
        for offset, value in ((5, 2), (18, 8), (24, 16), (68, 13), (76, 4)):
            original = data[offset]
            data[offset] = value
            with self.assertRaises(ValueError):
                dc.loads(elf)
            data[offset] = original

    def test_reject_unrelated_changes(self):
        def snapshot(variant):
            data = dict(generated={'HarnessState.cpp':variant, 'Core.cpp':1}, content={'a':1})
            if variant == 'assets':
                data['content'].clear()
            if variant == 'engine':
                data['generated']['Core.cpp'] = 2
            return data

        with patch.object(dc, 'inputs', side_effect=snapshot):
            dc.require_pair('A','B')
            for variant in ('assets','engine'):
                with self.assertRaises(ValueError):
                    dc.require_pair('A',variant)


if __name__ == '__main__':
    unittest.main()
