#pragma once
#include <cassert>
inline uint8_t testRing[32768];
inline void spu_memload(unsigned addr,const void* data,unsigned n){
    assert(addr>=4096 && addr+n<=4096+sizeof(testRing));
    std::memcpy(testRing+addr-4096,data,n);
}
