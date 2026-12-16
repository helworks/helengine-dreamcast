"""Test the PVR hooks offline on Linux. Provide an existing private Sweet Storage lease."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from apply import apply, HEADER
from validate import validate, Parser

MAIN = r'''
#include "helworks_trace.h"
#include <cassert>
#include <thread>

void worker();
static void block(unsigned word, unsigned state, unsigned list)
{
    unsigned data[8] = {word};
    hw_dc_trace::get()->ta(data, state, list);
}

int main(int argc, char **)
{
    auto *writer = hw_dc_trace::get();
    if (argc > 1) {
        assert(!writer);
        return 0;
    }
    assert(writer);
    writer->event("\"type\":\"init\",\"base\":%u,\"pass\":0,\"continuation\":0", 65536u);
    // Translucent, two-volume textured intensity: 64-byte header and 64-byte vertex.
    block(0x82000068,0,7);
    block(0x60000000,5,2);
    block(0xf0000000,2,2);
    block(0x60000000,6,2);
    block(0,2,2);
    writer->event("\"type\":\"start_render\",\"ticks\":100,\"passes\":1,\"context\":1,\"base\":65536,\"fb\":0");
    writer->event("\"type\":\"queued\"");
    std::thread render(worker);
    writer->event("\"type\":\"render_done\",\"ticks\":105,\"cycles\":5,\"jitter\":-1");
    render.join();
    writer->vblank(120);
}
'''

WORKER = r'''
#include "helworks_trace.h"
void worker()
{
    auto *w = hw_dc_trace::get();
    w->event("\"type\":\"process\",\"base\":65536,\"width\":640,\"height\":480,\"rtt\":0");
    w->event("\"type\":\"render\"");
    w->event("\"type\":\"present\"");
}
'''


class TestTrace(unittest.TestCase):
    def test_states(self):
        parser = Parser()
        def feed(pcw, state, group):
            parser.block(dict(hex=pcw.to_bytes(4,'little').hex()+'00'*28, state=state, list=group))
        feed(0x80000008,0,7)
        feed(0xf0000000,1,0)
        feed(0,1,0)
        feed(0x81000000,0,7)
        feed(0xe0000000,3,1)
        feed(0xdeadbeef,7,1)
        feed(0,3,1)
        self.assertEqual(parser.lists, {'opaque':1,'opaque_modifier':1})
        self.assertEqual(parser.params['vertex'],2)
        with self.assertRaisesRegex(ValueError, 'without header'):
            feed(0xe0000000,0,7)

    @unittest.skipUnless(os.name=='posix' and os.getenv('HELWORKS_SWEET_TEMP'), 'requires WSL lease')
    def test_threads_and_log(self):
        lease = Path(os.environ['HELWORKS_SWEET_TEMP'])
        self.assertEqual(lease.resolve(strict=True).parent, Path('/mnt/c/sweet-temp'))
        with tempfile.TemporaryDirectory(dir=lease) as tmp:
            folder = Path(tmp)
            env = dict(os.environ,TEMP=tmp,TMP=tmp,TMPDIR=tmp)
            env.pop('HELWORKS_DC_TRACE',None)
            exe = folder/'fixture'
            log = folder/'events.jsonl'
            sources = [folder/'main.cpp',folder/'worker.cpp']
            for f, text in zip(sources,(MAIN,WORKER)):
                f.write_text(text)
            subprocess.run(['g++','-std=c++17','-pthread','-Wall','-Wextra','-Werror','-I',HEADER.parent,
                            *sources,'-o',exe],env=env,check=True)
            subprocess.run([exe,'disabled'],env=env,check=True)
            enabled = dict(env, HELWORKS_DC_TRACE=str(log))
            subprocess.run([exe],env=enabled,check=True)
            original = log.read_bytes()
            subprocess.run([exe,'disabled'],env=enabled,check=True,capture_output=True)
            self.assertEqual(log.read_bytes(),original)
            summary = validate(log)
            self.assertEqual(summary['blocks'],5)
            self.assertEqual(summary['parameters'],{'polygon':1,'vertex':1,'end':1})
            self.assertEqual(summary['endedLists'],{'translucent':1})
            self.assertEqual(summary['intervals'][0]['present'],1)
            self.assertTrue(summary['closed'])
            log.write_bytes(b''.join(original.splitlines(keepends=True)[:-1]))
            self.assertFalse(validate(log,True)['closed'])
            with self.assertRaises(ValueError):
                validate(log)
            for bad in (original[:-1],original.replace(b'"blocks":5',b'"blocks":4'),
                        original.replace(b'"n":4',b'"n":7'),original.replace(b'"state":5',b'"state":1')):
                log.write_bytes(bad)
                with self.assertRaises(ValueError):
                    validate(log)

    @unittest.skipUnless(os.getenv('FLYCAST_TEST_SOURCE') and os.getenv('HELWORKS_SWEET_TEMP'),
                         'set FLYCAST_TEST_SOURCE to a prepared Flycast tree')
    def test_incremental_patch(self):
        lease = Path(os.environ['HELWORKS_SWEET_TEMP']).resolve(strict=True)
        self.assertEqual(lease.parent, Path('/mnt/c/sweet-temp'))
        with tempfile.TemporaryDirectory(dir=lease) as tmp:
            root = Path(tmp)
            source = Path(os.environ['FLYCAST_TEST_SOURCE'])
            for file in ('core/hw/pvr/ta.cpp','core/hw/pvr/Renderer_if.cpp','core/emulator.cpp'):
                (root/file).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source/file,root/file)
            apply(root)
            self.assertEqual((root/'core/hw/pvr'/HEADER.name).read_bytes(),HEADER.read_bytes())
            with self.assertRaisesRegex(ValueError,'already applied'):
                apply(root)


if __name__=='__main__':
    unittest.main()
