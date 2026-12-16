"""Read the Dreamcast application's own frozen drawable in the private Xvfb namespace.

Reading this
drawable has no guest side effects. Never read a root window or the user's display.
"""
import ctypes as c
import struct
import zlib

from dcsession import private_display, require, sha

Int, UInt, Long, Ptr = c.c_int, c.c_uint, c.c_ulong, c.c_void_p
P = c.POINTER
ref = c.byref


class Header(c.Structure):
    _fields_ = [('width',Int),('height',Int),('xoffset',Int),('format',Int),('data',Ptr),
                ('order',Int),('unit',Int),('bit_order',Int),('pad',Int),('depth',Int),
                ('stride',Int),('bpp',Int),('red',Long),('green',Long),('blue',Long)]


class Presentation:
    def __init__(self, pid):
        display = private_display()
        self.pid = pid
        self.lib = lib = c.CDLL('libX11.so.6')
        def bind(name,ret,*args):
            fn = getattr(lib,name)
            fn.restype,fn.argtypes = ret,args
        bind('XOpenDisplay',Ptr,c.c_char_p)
        bind('XCloseDisplay',Int,Ptr)
        bind('XDefaultRootWindow',Long,Ptr)
        bind('XInternAtom',Long,Ptr,c.c_char_p,Int)
        bind('XQueryTree',Int,Ptr,Long,P(Long),P(Long),P(P(Long)),P(UInt))
        bind('XGetWindowProperty',Int,Ptr,Long,Long,c.c_long,c.c_long,Int,Long,P(Long),P(Int),P(Long),P(Long),P(Ptr))
        bind('XGetGeometry',Int,Ptr,Long,P(Long),P(Int),P(Int),P(UInt),P(UInt),P(UInt),P(UInt))
        bind('XGetImage',P(Header),Ptr,Long,Int,Int,UInt,UInt,Long,Int)
        bind('XMoveWindow',Int,Ptr,Long,Int,Int)
        bind('XSync',Int,Ptr,Int)
        bind('XDestroyImage',Int,P(Header))
        bind('XFree',Int,Ptr)
        self.display = lib.XOpenDisplay(display.encode())
        require(self.display,'no private display')
        self.root = lib.XDefaultRootWindow(self.display)
        self.atom = lib.XInternAtom(self.display,b'_NET_WM_PID',1)
        self.window = None

    def close(self):
        if self.display:
            self.lib.XCloseDisplay(self.display)
            self.display = None

    def owned(self, window):
        if window==self.root or not self.atom:
            return False
        typ,fmt,n,left,data = Long(),Int(),Long(),Long(),Ptr()
        status = self.lib.XGetWindowProperty(self.display,window,self.atom,0,1,0,6,
                                            ref(typ),ref(fmt),ref(n),ref(left),ref(data))
        try:
            return (status==0 and typ.value==6 and fmt.value==32 and n.value==1 and data.value
                    and c.cast(data,P(Long))[0]==self.pid)
        finally:
            if data:
                self.lib.XFree(data)

    def locate(self):
        parent,root,children,n = Long(),Long(),P(Long)(),UInt()
        require(self.lib.XQueryTree(self.display,self.root,ref(root),ref(parent),
                                   ref(children),ref(n)),'missing window tree')
        try:
            owned = [children[i] for i in range(n.value) if self.owned(children[i])]
        finally:
            if children:
                self.lib.XFree(children)
        candidates = []
        for win in owned:
            x,y,w,h,b,d = Int(),Int(),UInt(),UInt(),UInt(),UInt()
            if self.lib.XGetGeometry(self.display,win,ref(root),ref(x),ref(y),ref(w),ref(h),ref(b),ref(d)):
                if 200<=w.value<=1280 and 150<=h.value<=800 and d.value==24:
                    candidates.append((win,w.value,h.value))
        require(len(candidates)==1,'expected a single Dreamcast drawable')
        self.window = candidates[0]

    def place(self,x):
        self.locate()
        win,w,h = self.window
        require(self.owned(win) and x in (0,640) and w==640 and h==480,'unexpected game window')
        self.lib.XMoveWindow(self.display,win,x,0)
        self.lib.XSync(self.display,0)

    def rgb(self):
        if self.window is None:
            self.locate()
        win,w,h = self.window
        require(win!=self.root and self.owned(win),'lost guest drawable ownership')
        ptr = self.lib.XGetImage(self.display,win,0,0,w,h,0xffffff,2)
        require(ptr,'empty Dreamcast drawable')
        try:
            image = ptr.contents
            require((image.width,image.height,image.order,image.stride,image.bpp)==(w,h,0,w*4,32)
                    and (image.red,image.green,image.blue)==(0xff0000,0xff00,0xff),'unexpected pixel layout')
            raw = c.string_at(image.data,w*h*4)
        finally:
            self.lib.XDestroyImage(ptr)
        rgb = bytearray(w*h*3)
        rgb[0::3],rgb[1::3],rgb[2::3] = raw[2::4],raw[1::4],raw[::4]
        return w,h,bytes(rgb)


def image(w,h,rgb,destination=None):
    require(len(rgb)==3*w*h and w*h>0,'wrong RGB size')
    data = dict(width=w,height=h,rgb=sha(rgb))
    if destination is not None:
        def chunk(name,raw):
            return struct.pack('>I',len(raw))+name+raw+struct.pack('>I',zlib.crc32(name+raw))
        lines = b''.join(b'\0'+rgb[y*w*3:(y+1)*w*3] for y in range(h))
        header = struct.pack('>IIBBBBB',w,h,8,2,0,0,0)
        png = (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)+chunk(b'IDAT',zlib.compress(lines,2))+chunk(b'IEND',b''))
        with destination.open('xb') as stream:
            stream.write(png)
        data['png'] = sha(png)
    return data
