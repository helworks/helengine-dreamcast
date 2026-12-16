#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>

namespace helengine::dreamcast {
/// A checked, borrowed Helvideo stream. Both cursors address the same packets.
class DreamcastHvid {
    const uint8_t* base_ = nullptr;
    uint32_t count_ = 0;

    static uint32_t word(const uint8_t* p) {
        uint32_t value;
        std::memcpy(&value,p,4);
        return value;
    }
    static uint32_t crc(const uint8_t* data, unsigned bytes, uint32_t value = 0) {
        static const uint32_t table[] = {
            0,0x1db71064,0x3b6e20c8,0x26d930ac,0x76dc4190,0x6b6b51f4,0x4db26158,0x5005713c,
            0xedb88320,0xf00f9344,0xd6d6a3e8,0xcb61b38c,0x9b64c2b0,0x86d3d2d4,0xa00ae278,0xbdbdf21c};
        value=~value;
        while(bytes--) {
            value^=*data++;
            value=table[value&15]^(value>>4);
            value=table[value&15]^(value>>4);
        }
        return ~value;
    }
    static constexpr unsigned Packet=13312, Picture=10240;
public:
    static constexpr unsigned Samples=1470, Rate=22050;
    unsigned frames() const { return count_; }
    /// Validate all offsets before making any packet available to PVR or AICA.
    bool open(const uint8_t* p, unsigned size) {
        base_=nullptr;
        count_=0;
        if(!p || size<128 || std::memcmp(p,"HVID",4) || word(p+4)!=0x600001 ||
           word(p+8)!=128 || word(p+12)!=0x00800100 || word(p+16)!=16 || word(p+20)!=9 ||
           word(p+24)!=15 || word(p+28)!=1 || std::memcmp(p+32,"DCVQS16L",8) ||
           word(p+40)!=Rate || word(p+44)!=0x100001 || word(p+56)!=Packet ||
           word(p+68) || word(p+72)!=size || word(p+76) || word(p+84) || word(p+88) ||
           crc(p,92)!=word(p+92))return false;
        const unsigned n=word(p+48);
        if(!n || n>size/Packet)return false;
        const unsigned index=128+n*Packet, entries=(n+14)/15;
        if(index>size || size-index!=entries*16 || word(p+52)!=n*Samples ||
           word(p+60)!=entries || word(p+64)!=index || crc(p+index,size-index)!=word(p+80))return false;
        for(unsigned i=0;i<n;i++) {
            const unsigned offset=128+Packet*i;
            const auto* frame=p+offset;
            if(std::memcmp(frame,"FRM1",4) || word(frame+4)!=i || word(frame+8)!=i*Samples ||
               word(frame+12)!=i*Samples || word(frame+16)!=Samples*2 || word(frame+20)!=Picture ||
               word(frame+24)!=Packet || crc(frame+32,Samples*2+Picture,crc(frame,28))!=word(frame+28))
                return false;
            if(i%15==0) {
                const auto* item=p+index+i/15*16;
                if(word(item)!=i || word(item+4)!=i*Samples || word(item+8)!=offset || word(item+12))return false;
            }
        }
        base_=p+128+32;
        count_=n;
        return true;
    }
    /// Write one VQ image as DCTX v2. The unused lower Morton quadrants are blank.
    bool texture(unsigned frame,uint8_t* dst,unsigned size) const {
        if(frame>=count_ || !dst || size<18448)return false;
        const uint16_t header[]={0x4344,0x5854,2,9,256,256,128,0};
        std::memcpy(dst,header,16);
        auto* image=base_+frame*Packet+Samples*2;
        std::memcpy(dst+16,image,2048+4096);
        std::memset(dst+16+6144,0,4096);
        std::memcpy(dst+16+10240,image+6144,4096);
        std::memset(dst+16+14336,0,4096);
        return true;
    }
    /// Read arbitrary PCM blocks, including reads crossing one or more video boundaries.
    static void audio(const void* source,unsigned first,uint8_t* target,unsigned length) {
        const auto& stream=*static_cast<const DreamcastHvid*>(source);
        while(length && first<stream.count_*Samples*2) {
            unsigned frame=first/(Samples*2),offset=first%(Samples*2);
            unsigned bytes=std::min(length,Samples*2-offset);
            std::memcpy(target,stream.base_+frame*Packet+offset,bytes);
            length-=bytes;
            target+=bytes;
            first+=bytes;
        }
        std::memset(target,0,length);
    }
};

/// Extend the hardware's looping position to a cumulative sample clock.
struct DreamcastSampleClock {
    unsigned played=0;
    unsigned advance(unsigned position, unsigned period) {
        unsigned previous=played%period;
        played+=position>=previous?position-previous:period-previous+position;
        return played;
    }
};
}
