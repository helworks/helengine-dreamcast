"""PVR RGB565 VQ with 22.05 kHz mono PCM in the Helvideo packet grammar."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys

ALIGNMENT = 128
VIDEO = 2048 + 128*64
SAMPLES = 1470
PACKET = 13312


def validate_header(h):
    if (h['video_codec'],h['audio_codec'],h['width'],h['height'],h['dar_num'],h['dar_den'],
        h['fps_num'],h['fps_den'],h['sample_rate'],h['channels'],h['bit_depth'],
        h['max_packet_bytes']) != (b'DCVQ',b'S16L',256,128,16,9,15,1,22050,1,16,PACKET):
        raise ValueError('Unsupported Dreamcast HVID profile')


def audio_span(frame, header):
    return frame*SAMPLES, SAMPLES*2


def validate_packet(header, video, audio):
    if len(video)!=VIDEO or len(audio)!=SAMPLES*2:
        raise ValueError('Incomplete Dreamcast VQ picture or PCM block')


def mux(pictures, pcm):
    import hvid_format as hvid
    count, remainder = divmod(len(pictures), VIDEO)
    if not count or remainder or not pcm or len(pcm)%2 or abs(len(pcm)-count*SAMPLES*2)>11025:
        raise ValueError('Incomplete movie or A/V difference greater than 250 ms')
    pcm = pcm.ljust(count*SAMPLES*2,b'\0')
    header = dict(magic=b'HVID',version=1,header_size=hvid.HEADER_SIZE,alignment=ALIGNMENT,
                  width=256,height=128,dar_num=16,dar_den=9,fps_num=15,fps_den=1,
                  video_codec=b'DCVQ',audio_codec=b'S16L',sample_rate=22050,channels=1,
                  bit_depth=16,frame_count=count,duration_samples=count*SAMPLES,max_packet_bytes=0,
                  index_count=(count+14)//15,flags=0,reserved=0)
    stream = BytesIO()
    stream.write(bytes(ALIGNMENT))
    entries = []
    for i in range(count):
        first,size = audio_span(i, header)
        hvid.write_packet(stream,header,entries,i,first,pcm[first*2:first*2+size],pictures[i*VIDEO:(i+1)*VIDEO])
    hvid.finalize(stream,header,entries)
    return stream.getvalue(),hvid.verify(stream,sys.modules[__name__])


def encode(source, mix, work):
    build = Path(work).resolve()/'encoder'
    project = Path(__file__).with_name('MovieVq.csproj')
    subprocess.run(['dotnet','build',project,'-c','Release','--artifacts-path',build,
                    '-p:NuGetAudit=false','--nologo','-v:q'],check=True)
    command = ['ffmpeg','-nostdin','-v','error','-i',source]
    raw = subprocess.check_output(command+['-an','-vf',
        'fps=15,scale=256:144:force_original_aspect_ratio=decrease:flags=lanczos,'
        'pad=256:144:(ow-iw)/2:(oh-ih)/2,scale=256:128,setsar=1',
        '-pix_fmt','rgba','-f','rawvideo','pipe:1'])
    pictures = subprocess.check_output(['dotnet',build/'bin/MovieVq/release/MovieVq.dll'],input=raw)
    pcm = subprocess.check_output(command+['-filter_complex',mix,'-map','[m]','-vn',
                                            '-ar','22050','-ac','1','-f','s16le','pipe:1'])
    return mux(pictures, pcm)
