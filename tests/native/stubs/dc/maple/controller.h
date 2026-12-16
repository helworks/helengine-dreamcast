#pragma once
#include <dc/maple.h>
enum { CONT_A=4, CONT_B=2, CONT_X=1024, CONT_Y=512, CONT_START=8,
       CONT_DPAD_UP=16, CONT_DPAD_DOWN=32, CONT_DPAD_LEFT=64, CONT_DPAD_RIGHT=128 };
struct cont_state_t { int buttons, joyx, joyy, ltrig, rtrig; };
inline cont_state_t testPad;
inline void* maple_dev_status(maple_device_t*) { return &testPad; }
