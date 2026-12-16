"""Add passive PVR hooks to a private Flycast copy with EmuCap already applied."""
import argparse
from pathlib import Path

HEADER = Path(__file__).with_name('helworks_trace.h')


def event(kind, extra='', args=''):
    text = f'"type":"{kind}"' + extra
    return 'event("' + text.replace('"', '\\"') + '"' + (', ' + args if args else '') + ')'


def before(anchor, call):
    indent = anchor[:len(anchor)-len(anchor.lstrip())]
    return anchor, indent+'if (auto *hwTrace = hw_dc_trace::get())\n'+indent+'\thwTrace->'+call+';\n'+anchor


def after(anchor, call):
    line = before(anchor, call)[1]
    return anchor, anchor+'\n'+line[:-len(anchor)-1]


def apply(root):
    core = root.resolve(strict=True)/'core'
    pvr = core/'hw/pvr'
    edits = {
        pvr/'ta.cpp': [
            after('\tta_fsm_cl = 7;', event('init', ',"base":%u,"pass":%u,"continuation":%u',
                                            'unsigned(TA_OL_BASE), unsigned(taRenderPass), unsigned(continuation)')),
            before('\t\tINFO_LOG(PVR, "Warning: data sent to TA prior to ListInit. Ignored");',
                   event('ignored')),
            before('\t\tINFO_LOG(PVR, "Warning: TA data buffer overflow");', event('overflow')),
            before('\t*dst = *data;', 'ta(data, ta_cur_state, ta_fsm_cl)'),
            ('void ta_vtx_SoftReset()\n{', 'void ta_vtx_SoftReset()\n{\n\tif (auto *hwTrace = hw_dc_trace::get())\n'
                                           '\t\thwTrace->'+event('reset')+';'),
        ],
        pvr/'Renderer_if.cpp': [
            before('\tscheduleRenderDone(ctx);',
                   event('start_render', ',"ticks":%llu,"passes":%d,"context":%u,"base":%u,"fb":%u',
                         'static_cast<unsigned long long>(sh4_sched_now64()), count, unsigned(ctx != nullptr), '
                         'ctx ? unsigned(ctx->Address) : 0u, unsigned(FB_W_SOF1)')),
            before('\t\tpvrQueue.enqueue(PvrMessageQueue::Render);', event('queued')),
            before('\t\t\t\trenderer->Process(taContext);',
                   event('process', ',"base":%u,"width":%d,"height":%d,"rtt":%u',
                         'unsigned(taContext->Address), width, height, unsigned(taContext->rend.isRTT)')),
            after('\t\t\t\trenderer->Render();', event('render')),
            after('\t\trenderer->RenderFramebuffer(config);', event('framebuffer')),
            after('\t\t\tpresented = true;', event('present')),
            before('\tif (pend_rend && config::ThreadedRendering)',
                   event('render_done', ',"ticks":%llu,"cycles":%d,"jitter":%d',
                         'static_cast<unsigned long long>(sh4_sched_now64()), cycles, jitter')),
        ],
        core/'emulator.cpp': [before('\temucap_service();', 'vblank(sh4_sched_now64())')],
    }
    sources = {}
    for path, changes in edits.items():
        if path.resolve(strict=True) != path:
            raise ValueError('linked source')
        text = path.read_text(encoding='utf8')
        if 'hw_dc_trace::' in text:
            raise ValueError('already applied')
        for anchor, replacement in changes:
            if text.count(anchor) != 1:
                raise ValueError(f'{path.name}: expected one {anchor!r}')
            text = text.replace(anchor, replacement)
        include = 'hw/pvr/' if path.parent == core else ''
        sources[path] = f'#include "{include}{HEADER.name}"\n'+text
    with (pvr/HEADER.name).open('xb') as out:
        out.write(HEADER.read_bytes())
    for path, text in sources.items():
        path.write_bytes(text.encode('utf8'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    apply(parser.parse_args().root)
