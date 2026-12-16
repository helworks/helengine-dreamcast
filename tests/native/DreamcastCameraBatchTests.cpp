#include "platform/dreamcast/DreamcastCameraBatch.hpp"
#include <cstdio>
#include <initializer_list>
using namespace helengine::dreamcast;
static GeometryFrame fast,reference;
int main(){
    DreamcastCameraBatch sink;
    if(sink.begin(fast,640,480,300,0,64,8,4096) || !sink.begin(fast,640,480,300,400,64,8,4096))return 1;
    const ColorRgba tint{1,1,1,1};
    const Matrix4x4 camera{{{1,0,0,0},{0,-1,-.15f,0},{0,0,1,0},{0,0,0,1}}};
    const TriangleIndex index[]={{0,1,2}};
    for(int z:{64,4}){
        const SourceVertex src[]={{{0,0,float(z)},tint,{},0,0},{{8,0,64},tint,{},1,0},{{0,8,64},tint,{},0,1}};
        if(!sink.append(nullptr,{0,0,z*64,0,0},{512,0,4096,1,0},{0,512,4096,0,1},tint))return 2;
        if(appendGeometry({src,3,index,1,false,true},camera,{640,480,2.f*std::atan(.6f),8,4096},reference)
           !=GeometryStatus::Ok)return 3;
    }
    if(fast.triangleCount!=3 || fast.triangleCount!=reference.triangleCount || fast.batchCount!=1 ||
       fast.batches[0].triangleCount!=3 || fast.emittedVertexCount!=9)return 4;
    for(int i=0;i<3;i++)for(int j=0;j<3;j++){
        auto a=fast.triangles[i].vertices[j],b=reference.triangles[i].vertices[j];
        if(std::fabs(a.x-b.x)>.001 || std::fabs(a.y-b.y)>.001 || a.z!=b.z || a.u!=b.u || a.v!=b.v)return 5;
    }
    std::puts("DC_CAMERA_BATCH_PASS projection=1 near_clip=1 uv=1");
}
