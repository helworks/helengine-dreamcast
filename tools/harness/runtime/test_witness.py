"""In-memory SH-4 ELF and Flycast receipts. No live emulator required."""
import struct
import unittest
from unittest.mock import Mock

import witness


PC = witness.RAM + 0x10000
CODE = b'\x0b\x00\x09\x00'


def elf(flags=6, duplicate=False):
    # ELF header, null / text / strings / symbols section headers, then payloads.
    header = bytearray(52)
    struct.pack_into('<6s', header, 0, b'\x7fELF\x01\x01')
    struct.pack_into('<HH', header, 16, 2, 42)
    struct.pack_into('<I', header, 32, 52)
    struct.pack_into('<HH', header, 46, 40, 4)
    strings = b'\0_' + witness.MENU.encode() + b'\0'
    symbols = struct.pack('<IIIBBH', 1, PC, 4, 18, 0, 1) * (2 if duplicate else 1)
    header += bytes(40)
    header += struct.pack('<10I', 0, 1, flags, PC, 212, 4, 0, 0, 2, 0)
    header += struct.pack('<10I', 0, 3, 0, 0, 216, len(strings), 0, 0, 1, 0)
    header += struct.pack('<10I', 0, 2, 0, 0, 216 + len(strings), len(symbols), 2, 0, 4, 16)
    return bytes(header) + CODE + strings + symbols


class WitnessTests(unittest.TestCase):
    def setUp(self):
        self.event = dict(pc=PC, breakpoint_id=3, registers=dict(pc=PC, r4=123))
        self.stop = dict(status='interrupted', reason='breakpoint', state='frozen', frame=7)
        self.queue = dict(events=[], dropped=0)
        self.calls = []
        self.g = Mock(frame=7)
        self.g.step.side_effect = self.advance
        self.g.call.side_effect = self.call
        self.g.registers.return_value = {'state': {'cpu.pc': PC, 'cpu.r4': 123}}
        self.g.read.return_value = CODE
        self.log, self.cb = Mock(), Mock()
        self.w = witness.Witness(self.g, self.log, self.cb)

    def call(self, method, args=None):
        self.calls.append((method, args))
        return dict(set_breakpoint=dict(id=3, set=True), poll_events=self.queue,
                    step=self.stop, clear_breakpoint=dict(cleared=1))[method]

    def advance(self, n):
        self.g.frame += n

    def arm(self):
        self.w.arm('menu', PC, CODE)
        self.queue['events'].append(self.event)

    def test_extract(self):
        self.assertEqual(witness._extract(elf(), witness.MENU), (PC, CODE))
        for bad in (elf(flags=2), elf(duplicate=True), elf()[:-1]):
            with self.assertRaises(ValueError):
                witness._extract(bad, witness.MENU)
        with self.assertRaises(ValueError):
            witness._extract(elf(), witness.SCENE)

    def test_step_across_hit(self):
        self.arm()
        interrupted = self.stop
        self.stop = dict(status='completed', frame=8, state='frozen')
        self.assertFalse(self.w.step())
        self.stop = dict(interrupted, frame=8)
        self.assertTrue(self.w.step())
        self.assertEqual(self.g.frame, 9)
        self.g.read.assert_called_once_with(0x10000, 4)
        self.cb.assert_called_once_with('menu', self.g.registers.return_value['state'])
        self.log.pc.assert_called_once_with('menu', 8, PC, PC, PC + 4)
        self.log.code.assert_called_once_with('menu', 8, witness.sha(CODE), witness.sha(CODE), 4)
        self.assertEqual(self.calls[-1], ('clear_breakpoint', {'id': 3}))
        self.w.close()

    def test_stale(self):
        self.queue['events'].append(self.event)
        with self.assertRaises(ValueError):
            self.arm()
        self.assertEqual(len(self.calls), 1)

    def test_reject_and_clear(self):
        for change in (lambda: self.event.update(pc=PC+2), lambda: self.queue.update(dropped=1),
                       lambda: self.event.update(breakpoint_id=4), lambda: self.stop.update(frame=8),
                       lambda: self.g.read.configure_mock(return_value=b'xxxx')):
            with self.subTest(change=change):
                self.setUp()
                self.arm()
                change()
                with self.assertRaises(ValueError):
                    self.w.step()
                self.assertEqual(self.calls[-1], ('clear_breakpoint', {'id': 3}))
                self.assertFalse(self.log.mock_calls)
                self.g.step.assert_not_called()

    def test_missing_hit(self):
        self.arm()
        with self.assertRaises(ValueError):
            self.w.close()
        self.assertIsNone(self.w.armed)

    def test_counter(self):
        self.g.read.return_value = b'\x01\x02\0\0'
        self.assertEqual(self.w.counter('scene', PC), 513)
        self.log.counter.assert_called_once_with('scene', 7, 513, PC - witness.RAM, b'\x01\x02\0\0')
        with self.assertRaises(ValueError):
            self.w.counter('scene', witness.RAM - 1)

    def test_elapsed(self):
        raw = struct.pack('<d', 1.5)
        self.g.read.return_value = raw
        self.assertEqual(self.w.elapsed(PC), 1500000)
        self.log.counter.assert_called_once_with('menu', 7, 1500000, PC - witness.RAM, raw)
        self.g.read.return_value = struct.pack('<d', float('nan'))
        with self.assertRaises(ValueError):
            self.w.elapsed(PC)

    def test_hud(self):
        def reads(obj, text):
            return [struct.pack('<I', obj), struct.pack('<II17x', obj + 0x48, len(text)), text + b'\0']
        held = reads(PC + 0x100, b'REV 1  GAIN 3')
        seen = reads(PC + 0x200, b'RESULT 19')
        self.g.read.side_effect = held + seen + seen + held
        self.assertEqual(self.w.hud(PC), ('REV 1  GAIN 3', 'RESULT 19'))
        self.assertEqual(self.w.result(PC), (0x10248, b'RESULT 19\0'))
        self.g.read.assert_called_with(0x10248, 10)
        with self.assertRaises(ValueError):
            self.w.result(PC)


if __name__ == '__main__':
    unittest.main()
