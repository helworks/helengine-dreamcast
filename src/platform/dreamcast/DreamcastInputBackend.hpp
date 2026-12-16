#pragma once

#include <cstdint>

namespace helengine::dreamcast {

/// Core button mask and signed stick axes, independent of generated containers.
struct DreamcastGamepad {
    bool connected = false;
    std::uint32_t buttons = 0;
    std::int16_t x = 0, y = 0, leftTrigger = 0, rightTrigger = 0;
};

DreamcastGamepad captureGamepad(int index) noexcept;

} // namespace helengine::dreamcast

#if defined(HELENGINE_DREAMCAST_HAS_GENERATED_CORE)

#include "IInputBackend.hpp"
#include <cstdint>

template <typename T> class Array;
class InputGamepadState;

namespace helengine::dreamcast {

/// Captures native Maple controllers into reusable Core gamepad snapshots.
class DreamcastInputBackend final : public ::IInputBackend {
public:
    DreamcastInputBackend();
    ::InputFrameState CaptureFrame() override;
private:
    ::Array<::InputGamepadState>* gamepadFrames_[2]{};
    std::uint8_t nextFrame_ = 0;
};

} // namespace helengine::dreamcast

#endif
