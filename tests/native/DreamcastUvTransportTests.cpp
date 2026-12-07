#include "platform/dreamcast/DreamcastGeometryPipeline.hpp"
#include "platform/dreamcast/DreamcastRasterRenderer.hpp"
#include <cmath>
#include <cstdio>
#include <limits>
using namespace helengine::dreamcast;
int main() {
    SourceVertex vertices[3] = {
        {{0,0,0.5f},{1,1,1,1},{}},
        {{1,0,2},{1,1,1,1},{}},
        {{0,1,2},{1,1,1,1},{}}
    };
    vertices[0].u=0; vertices[0].v=0;
    vertices[1].u=1; vertices[1].v=0;
    vertices[2].u=0; vertices[2].v=1;
    TriangleIndex triangle{0,1,2};
    const Matrix4x4 identity{{{1,0,0,0},{0,1,0,0},{0,0,1,0},{0,0,0,1}}};
    const GeometryConfig config{640,480,1.1f,1,10};
    auto output=std::make_unique<GeometryFrame>();
    const MeshView mesh{vertices,3,&triangle,1,false,true};
    if(processGeometry(mesh,identity,config,*output)!=GeometryStatus::Ok || output->triangleCount!=2)return 1;
    bool intersectionU=false, intersectionV=false;
    for(unsigned i=0;i<output->triangleCount;++i)for(const auto& vertex:output->triangles[i].vertices) {
        if(std::fabs(vertex.z-1.0f)<1e-5f) {
            intersectionU |= std::fabs(vertex.u-1.0f/3)<1e-5f && std::fabs(vertex.v)<1e-5f;
            intersectionV |= std::fabs(vertex.v-1.0f/3)<1e-5f && std::fabs(vertex.u)<1e-5f;
        }
    }
    if(!intersectionU || !intersectionV)return 2;
    ProjectedVertex vertex{10,20,0.5f,{1,0.5f,0,1}};vertex.u=0.25f;vertex.v=0.75f;
    const auto packet=renderer_detail::makeVertexPacket(vertex,true);
    if(packet.u!=vertex.u || packet.v!=vertex.v || packet.z!=vertex.z)return 3;
    vertices[1].u=std::numeric_limits<float>::quiet_NaN();
    if(processGeometry(mesh,identity,config,*output)!=GeometryStatus::NonFiniteInput || output->triangleCount!=0)return 4;
    std::puts("DC_UV_TRANSPORT_PASS clip_intersections=2 packet_uv=1 nonfinite_rejected=1");
}
