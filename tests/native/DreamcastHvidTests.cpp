#include "platform/dreamcast/DreamcastHvid.hpp"
#include <cstdio>
#include <vector>
using namespace helengine::dreamcast;

int main(int argc,char** argv) {
    DreamcastSampleClock clock;
    if(clock.advance(16380,16384)!=16380 || clock.advance(30,16384)!=16414 || argc!=2)return 1;
    auto* file=std::fopen(argv[1],"rb");
    if(!file)return 2;
    std::fseek(file,0,SEEK_END);
    std::vector<uint8_t> data(std::ftell(file));
    std::rewind(file);
    if(std::fread(data.data(),1,data.size(),file)!=data.size())return 3;
    std::fclose(file);
    DreamcastHvid stream;
    if(!stream.open(data.data(),data.size()) || stream.frames()<2)return 4;
    uint8_t rgb[18448],pcm[128];
    if(!stream.texture(0,rgb,sizeof(rgb)) || stream.texture(stream.frames(),rgb,sizeof(rgb)) ||
       stream.texture(0,rgb,sizeof(rgb)-1))return 5;
    DreamcastHvid::audio(&stream,2940-32,pcm,128);
    if(std::memcmp(pcm,&data[160+2940-32],32) || std::memcmp(pcm+32,&data[160+13312],96))return 6;
    if(stream.open(data.data(),data.size()-1))return 7;
    data[231]^=1;
    if(stream.open(data.data(),data.size()) || stream.frames())return 8;
    std::puts("DC_HVID_PASS crc=1 truncation=1 boundary=1 wrap=1");
}
