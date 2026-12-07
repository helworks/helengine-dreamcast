#include "platform/dreamcast/DreamcastRasterRenderer.hpp"
#include <cstdio>
#include <memory>
using namespace helengine::dreamcast;
int main() {
 auto frame=std::make_unique<GeometryFrame>();
 auto overlay=std::make_unique<AuthoredOverlayFrame>();
 frame->triangleCount=6006; frame->batchCount=26; overlay->glyphCount=100; overlay->roundedRectCount=2;
 if(!renderer_detail::fitsParameterBuffer(*frame,*overlay))return 1;
 frame->triangleCount=8192; overlay->glyphCount=512; overlay->roundedRectCount=64;overlay->sprites.spriteCount=64;
 if(renderer_detail::fitsParameterBuffer(*frame,*overlay))return 2;
 frame->triangleCount=0;frame->batchCount=0;
 if(!renderer_detail::fitsParameterBuffer(*frame,*overlay))return 3;
 overlay->roundedRectCount=kMaxRoundedRects+1;
 if(renderer_detail::fitsParameterBuffer(*frame,*overlay))return 4;
 std::puts("DC_FRAME_BUDGET_PASS gallery_worst_with_ui=accepted combined_overflow=rejected ui_caps=unchanged");
}
