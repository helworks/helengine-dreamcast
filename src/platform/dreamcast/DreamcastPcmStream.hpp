#pragma once
#include "DreamcastHvid.hpp"
#include <dc/sound/sound.h>
#include <dc/sound/aica_comm.h>
#include <dc/sound/sfxmgr.h>
#include <dc/spu.h>
#include <kos/timer.h>

namespace helengine::dreamcast {
/// A single mono voice with a circular AICA buffer fed from a borrowed byte stream.
/// Keep polling during video, simulation, and draw waits. Late writes fail explicitly.
class DreamcastPcmStream {
public:
    using Read = void(*)(const void*,unsigned,uint8_t*,unsigned);
private:
    static constexpr unsigned Ring=32768, Block=2048;
    int channel_=-1;
    unsigned address_=0, bytes_=0, width_=0, written_=0;
    uint64_t last_=0;
    const void* source_=nullptr;
    Read read_=nullptr;
    DreamcastSampleClock clock_{};
    alignas(32) uint8_t buffer_[Block];
    void fill() {
        unsigned amount=written_<bytes_?std::min(Block,bytes_-written_):0;
        if(amount) {
            if(read_)read_(source_,written_,buffer_,amount);
            else std::memcpy(buffer_,static_cast<const uint8_t*>(source_)+written_,amount);
        }
        if(amount<Block)std::memset(buffer_+amount,0,Block-amount);
        spu_memload(address_+written_%Ring,buffer_,Block);
        written_+=Block;
    }
public:
    bool initialize() {
        if(channel_>=0 || snd_init()<0)return false;
        channel_=snd_sfx_chn_alloc();
        if(channel_<0)return false;
        address_=snd_mem_malloc(Ring);
        if(!address_) { snd_sfx_chn_free(channel_); channel_=-1; return false; }
        return true;
    }
    void stop() {
        if(channel_>=0 && source_)snd_sfx_stop(channel_);
        source_=nullptr;
    }
    ~DreamcastPcmStream() {
        stop();
        if(address_)snd_mem_free(address_);
        if(channel_>=0)snd_sfx_chn_free(channel_);
    }
    DreamcastPcmStream()=default;
    DreamcastPcmStream(const DreamcastPcmStream&)=delete;
    DreamcastPcmStream& operator=(const DreamcastPcmStream&)=delete;
    bool play(const void* source,unsigned bytes,unsigned width,Read reader=nullptr) {
        if(!address_ || !source || !bytes || (width!=1 && width!=2) || bytes%width)return false;
        stop();
        source_=source; read_=reader; width_=width; bytes_=bytes;
        written_=0; clock_={};
        while(written_<Ring)fill();
        AICA_CMDSTR_CHANNEL(packet,cmd,ch);
        std::memset(packet,0,sizeof(packet));
        cmd->cmd=AICA_CMD_CHAN;
        cmd->cmd_id=channel_;
        cmd->size=AICA_CMDSTR_CHANNEL_SIZE;
        ch->cmd=AICA_CH_CMD_START;
        ch->base=address_;
        ch->type=width==2?AICA_SM_16BIT:AICA_SM_8BIT;
        ch->length=ch->loopend=Ring/width;
        ch->loop=1;
        ch->freq=22050;
        ch->vol=255;
        ch->pan=128;
        if(snd_sh4_to_aica(packet,cmd->size)<0)return false;
        // Let the ARM apply the command before observing a reused channel.
        thd_sleep(6);
        last_=timer_ns_gettime64();
        return true;
    }
    unsigned played() const { return clock_.played; }
    bool poll() {
        if(!source_)return false;
        const auto now=timer_ns_gettime64();
        if(now-last_>1000000000ULL*(Ring-Block)/width_/22050)return false;
        last_=now;
        unsigned position=snd_get_pos(channel_);
        if(position>=Ring/width_)return false;
        unsigned consumed=clock_.advance(position,Ring/width_)*width_;
        if(consumed>=written_)return false;
        while(written_+Block<=consumed+Ring)fill();
        return true;
    }
};
}
