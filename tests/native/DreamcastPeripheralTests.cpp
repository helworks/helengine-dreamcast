#include "platform/dreamcast/DreamcastInputBackend.hpp"
#include "platform/dreamcast/DreamcastSoundEffects.hpp"
#include <dc/maple/controller.h>
#include <cstdio>

using namespace helengine::dreamcast;

int main() {
    testPad = {CONT_A | CONT_X | CONT_START | CONT_DPAD_LEFT, -128, 127, 64, 65};
    const auto pad = captureGamepad(0);
    if (!pad.connected || pad.buttons != (1 | 4 | 16384 | 4096 | 512) ||
        pad.x != -32768 || pad.y != 32385 || pad.leftTrigger != 8192 ||
        pad.rightTrigger != 8320 || captureGamepad(1).connected) return 1;
    {
        std::int16_t samples[32]{};
        DreamcastSoundEffects<2> sounds;
        if (sounds.load(samples, 15, 11025) || sounds.load(samples, 16, 11025) ||
            allocated || sounds.play(0, 150)) return 2;
        capacity = 2;
        if (!sounds.load(samples, 16, 11025) || !sounds.play(1, 150) ||
            sounds.play(2, 150)) return 3;
    }
    if (allocated) return 4;
    std::puts("DC_PERIPHERALS_PASS maple=1 pcm=1 partial_cleanup=1");
}
