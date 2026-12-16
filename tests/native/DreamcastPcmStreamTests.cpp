#include "platform/dreamcast/DreamcastPcmStream.hpp"
#include <cstdio>

using namespace helengine::dreamcast;
int main(){
    uint8_t pcm[32768+82];
    std::memset(pcm,41,32768);
    std::memset(pcm+32768,19,82);
    DreamcastPcmStream stream;
    if(stream.poll() || !stream.initialize() || stream.initialize())return 1;
    if(stream.play(pcm,3,2) || !stream.play(pcm,sizeof(pcm),2))return 2;
    if(testChannel.freq!=22050 || testChannel.length!=16384 || testRing[0]!=41)return 3;
    testPosition=1023;
    if(!stream.poll() || testRing[0]!=41)return 4;
    testPosition=1024;
    if(!stream.poll() || testRing[81]!=19 || testRing[82] || testRing[2048]!=41)return 5;
    testPosition=16382;
    if(!stream.poll())return 6;
    testPosition=22;
    if(!stream.poll() || stream.played()!=16406)return 7;
    if(!stream.play(pcm,sizeof(pcm),1) || stream.played() || testChannel.length!=32768)return 8;
    testTime+=1500000000;
    if(stream.poll())return 9;
    stream.stop();
    if(stream.poll())return 10;
    std::puts("DC_PCM_PASS refill=1 padding=1 wrap=1 restart=1 underrun=1");
}
