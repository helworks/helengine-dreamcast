#pragma once
using sfxhnd_t = unsigned;
constexpr unsigned SFXHND_INVALID = 0;
inline int allocated = 0, capacity = 1;
inline unsigned snd_sfx_load_raw_buf(char*, unsigned len, unsigned hz, int bits, int channels) {
    if (len != 32 || hz != 11025 || bits != 16 || channels != 1 || allocated >= capacity) return 0;
    return ++allocated;
}
inline void snd_sfx_unload(unsigned) { --allocated; }
inline int snd_sfx_play(unsigned handle, int vol, int pan) {
    return handle == 2 && vol == 150 && pan == 128 ? 0 : -1;
}
