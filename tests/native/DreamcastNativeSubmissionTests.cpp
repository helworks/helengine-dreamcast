#include "platform/dreamcast/DreamcastRasterRenderer.hpp"
#include "platform/dreamcast/DreamcastVideo.hpp"
#include <dc/pvr.h>
#include <cstdio>
#include <memory>
using namespace helengine::dreamcast;
int main(){
 DreamcastRasterRenderer renderer;VideoState video{640,480,60,true};
 if(!renderer.initialize(video,{}) || fake_pvr::bufferBytes!=1048576)return 1;
 auto frame=std::make_unique<GeometryFrame>();auto overlay=std::make_unique<AuthoredOverlayFrame>();
 SpriteTexture a{reinterpret_cast<void*>(0x1000),64,32,64},b{reinterpret_cast<void*>(0x2000),64,64,32};
 frame->triangleCount=2;frame->emittedVertexCount=6;frame->batchCount=2;frame->batches[0]={0,1,&a};frame->batches[1]={1,1,&b};
 for(unsigned i=0;i<2;++i)for(unsigned v=0;v<3;++v)frame->triangles[i].vertices[v]={10.0f+v,20.0f+v,0.25f+0.25f*i,{1,1,1,1},0.5f,0.5f};
 fake_pvr::reset();
 if(!renderer.renderFrame(*frame,*overlay,{0,0,0,1}) || fake_pvr::scenes!=1 || fake_pvr::finishes!=1 || fake_pvr::clears!=1 || fake_pvr::lists!=1 || fake_pvr::headers.size()!=2 || fake_pvr::vertices.size()!=6)return 2;
 if(fake_pvr::headers[0].words[1]!=0x1000 || fake_pvr::headers[1].words[1]!=0x2000)return 3;
 for(const auto& h:fake_pvr::headers)if(h.words[2]!=PVR_DEPTHCMP_GREATER || h.words[3]!=PVR_DEPTHWRITE_ENABLE || h.words[5]!=PVR_TXRENV_MODULATE)return 4;
 if(fake_pvr::vertices[0].u!=0.25f || fake_pvr::vertices[0].v!=0.5f || fake_pvr::vertices[3].u!=0.5f || fake_pvr::vertices[3].v!=0.25f)return 5;
 if(fake_pvr::lastList!=PVR_LIST_OP_POLY)return 9;
 renderer.shutdown();
 RendererConfig cutout{};
 cutout.punchThroughGeometry=true;
 if(!renderer.initialize(video,cutout))return 10;
 fake_pvr::reset();
 if(!renderer.renderFrame(*frame,*overlay,{0,0,0,1}) || fake_pvr::lastList!=PVR_LIST_PT_POLY ||
    fake_pvr::headers.size()!=2 || fake_pvr::headers[0].words[5]!=PVR_TXRENV_MODULATEALPHA ||
    fake_pvr::headers[0].words[3]!=PVR_DEPTHWRITE_ENABLE)return 11;
 frame->batches[1].firstTriangle=0;fake_pvr::reset();
 if(renderer.renderFrame(*frame,*overlay,{0,0,0,1}) || fake_pvr::scenes!=0)return 6;
 renderer_detail::resetDiagnosticSnapshot();frame->batches[1].firstTriangle=1;
 frame->triangleCount=8192;frame->emittedVertexCount=24576;frame->batchCount=1;frame->batches[0]={0,8192,nullptr};
 for(unsigned i=1;i<8192;++i) { frame->triangles[i]=frame->triangles[0]; }
 fake_pvr::reset();
 if(renderer.renderFrame(*frame,*overlay,{0,0,0,1}) || fake_pvr::scenes!=0)return 7;
 renderer_detail::resetDiagnosticSnapshot();fake_pvr::reset();
 if(!renderer.waitIdle() || fake_pvr::fences!=std::vector<char>{'T','R'})return 8;
 renderer.shutdown();
 std::puts("DC_NATIVE_SUBMISSION_PASS single_scene=1 clears=1 global_depth=1 per_batch_textures=2 uv_extents=1 malformed_and_budget_fail_before_scene=1 fence_order=TR");
}
