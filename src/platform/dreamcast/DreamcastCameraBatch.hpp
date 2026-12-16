#pragma once
#include "DreamcastGeometryPipeline.hpp"
#include <cmath>

namespace helengine::dreamcast {
/// A textured triangle list already transformed into camera space (+Y down).
/// The caller supplies finite signed fixed-point coordinates. Only triangles
/// crossing the depth range need the general mesh transform and clipper.
class DreamcastCameraBatch {
    GeometryFrame* frame_=nullptr;
    float cx_=0,cy_=0,focal_=0,units_=0;
    GeometryConfig config_{};
    Matrix4x4 matrix_{{{1,0,0,0},{0,-1,0,0},{0,0,1,0},{0,0,0,1}}};
public:
    struct Vertex {int x,y,z;float u,v;};
    bool begin(GeometryFrame& frame,unsigned w,unsigned h,float centerY,float focal,float units,
               float nearPlane,float farPlane) {
        frame_=nullptr;
        resetGeometryFrame(frame);
        if(!w || !h || !(units>0 && focal>0 && nearPlane>0 && farPlane>nearPlane) ||
           !std::isfinite(centerY+focal+units+nearPlane+farPlane))return false;
        frame_=&frame;
        cx_=w*.5f; cy_=centerY; focal_=focal; units_=units;
        config_={float(w),float(h),2.f*std::atan(.5f*h/focal),nearPlane,farPlane};
        matrix_.m[1][2]=(.5f*h-centerY)/focal;
        return true;
    }

    /// Batch adjacent draws using the same material. The renderer validates
    /// UV and color values on the completed frame before TA submission.
    bool append(const SpriteTexture* texture,const Vertex& a,const Vertex& b,const Vertex& c,ColorRgba tint) {
        if(!frame_ || frame_->overflow)return false;
        auto& out=*frame_;
        const uint16_t start=out.triangleCount;
        auto inside=[&](int z){return z>=config_.nearPlane*units_ && z<=config_.farPlane*units_;};
        if(inside(a.z) && inside(b.z) && inside(c.z)){
            if(start==GeometryFrame::kMaxTriangles){out.overflow=true;return false;}
            auto project=[&](ProjectedVertex& v,const Vertex& p){
                float q=1.f/p.z;
                float scale=q*focal_;
                v={cx_+p.x*scale,cy_+p.y*scale,q*units_,tint,p.u,p.v};
            };
            auto& points=out.triangles[start].vertices;
            project(points[0],a);project(points[1],b);project(points[2],c);
            float area=(points[1].x-points[0].x)*(points[2].y-points[0].y)-
                       (points[1].y-points[0].y)*(points[2].x-points[0].x);
            if(std::fabs(area)<=1.e-5f){++out.rejectedTriangleCount;return true;}
            ++out.triangleCount;
            out.emittedVertexCount+=3;
        }else{
            auto source=[&](const Vertex& p){
                return SourceVertex{{p.x/units_,p.y/units_,p.z/units_},tint,{},p.u,p.v};
            };
            const SourceVertex vertices[]={source(a),source(b),source(c)};
            const TriangleIndex indices[]={{0,1,2}};
            if(appendGeometry({vertices,3,indices,1,false,true},matrix_,config_,out)!=GeometryStatus::Ok){
                frame_=nullptr;
                return false;
            }
            if(start==out.triangleCount)return true;
        }
        if(!out.batchCount || out.batches[out.batchCount-1].texture!=texture){
            if(out.batchCount>=GeometryFrame::kMaxBatches){out.overflow=true;return false;}
            out.batches[out.batchCount++]={start,0,texture};
        }
        out.batches[out.batchCount-1].triangleCount+=out.triangleCount-start;
        return true;
    }
};
}
