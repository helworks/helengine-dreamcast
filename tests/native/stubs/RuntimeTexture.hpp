#pragma once
#include <cstdint>
class RuntimeTexture {
public:
 virtual ~RuntimeTexture()=default;
 virtual void Dispose(){}
 void set_Width(std::int32_t){}
 void set_Height(std::int32_t){}
};
