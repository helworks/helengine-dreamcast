#pragma once
struct maple_device_t {};
inline maple_device_t port;
constexpr int MAPLE_FUNC_CONTROLLER = 1;
inline maple_device_t* maple_enum_type(int i, int) { return i == 0 ? &port : nullptr; }
