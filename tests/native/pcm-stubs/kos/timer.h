#pragma once
inline uint64_t testTime;
inline uint64_t timer_ns_gettime64(){return testTime;}
inline void thd_sleep(unsigned ms){testTime+=ms*1000000ull;}
