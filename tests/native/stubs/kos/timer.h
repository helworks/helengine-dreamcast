#pragma once
#include <cstdint>
inline std::uint64_t timer_ns_gettime64(){static std::uint64_t tick=0;return ++tick;}
