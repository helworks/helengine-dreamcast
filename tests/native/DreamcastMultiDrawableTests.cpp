#include "platform/dreamcast/DreamcastAuthoredFrame.hpp"
#include "platform/dreamcast/DreamcastCubeMesh.hpp"
#include <cmath>
#include <cstdio>

using namespace helengine::dreamcast;

struct Sink final : IAuthoredFrameSink {
    unsigned calls = 0, red = 0, blue = 0;
    bool present(const GeometryFrame& geometry, const AuthoredOverlayFrame&,
                 const ColorRgba&) noexcept override {
        ++calls;
        for (unsigned i = 0; i < geometry.triangleCount; ++i) {
            const auto& c = geometry.triangles[i].vertices[0].color;
            if (c.r > 0.9f && c.b < 0.1f) ++red;
            if (c.b > 0.9f && c.r < 0.1f) ++blue;
        }
        return true;
    }
};

Matrix4x4 identity() {
    return Matrix4x4{{{1,0,0,0},{0,1,0,0},{0,0,1,0},{0,0,0,1}}};
}

int main() {
    AuthoredFrameAssembler assembler;
    Sink sink;
    AuthoredCameraState camera{identity(),0.1f,100.0f,{0,0,1,1},false,true,true,false,
                               {0.1f,0.2f,0.3f,1},kAuthoredVerticalFovRadians};
    AuthoredDrawState first{identity(),cubeMesh(),true,{1,0,0,1},false};
    first.worldFromModel.m[0][3] = -1.5f;
    first.worldFromModel.m[2][3] = -6.0f;
    AuthoredDrawState second = first;
    second.worldFromModel.m[0][3] = 1.5f;
    second.worldFromModel.m[2][3] = -8.0f;
    second.materialColor = ColorRgba{0,0,1,1};
    assembler.begin(640,480);
    if (assembler.setCamera(camera) != AuthoredFrameStatus::Ok ||
        assembler.addDrawable(first) != AuthoredFrameStatus::Ok) return 2;
    const auto status = assembler.addDrawable(second);
    if (status != AuthoredFrameStatus::Ok) {
        std::printf("DC_MULTI_DRAW_RED second_mesh=%s expected=ok\n",authoredFrameStatusName(status));
        return 1;
    }
    if (assembler.present(sink) != AuthoredFrameStatus::Ok || sink.calls != 1 ||
        sink.red == 0 || sink.blue == 0 || assembler.summary().drawableCount != 2) return 3;
    assembler.begin(640,480);
    if (assembler.setCamera(camera) != AuthoredFrameStatus::Ok) return 4;
    first.modulateVertexColor = true;
    first.materialColor = ColorRgba{0.5f,0.5f,0.5f,1};
    for (unsigned i = 0; i < 60; ++i) {
        if (assembler.addDrawable(i % 2 ? first : second) != AuthoredFrameStatus::Ok) return 5;
    }
    if (assembler.present(sink) != AuthoredFrameStatus::Ok || sink.calls != 2 ||
        assembler.geometry().batchCount != 60 || assembler.geometry().triangleCount != 60 * 12) return 6;
    const auto& front = assembler.geometry().triangles[12].vertices[0].color;
    if (front.r != 0.5f || front.g != 0 || front.b != 0) return 7;
    std::printf("DC_MULTI_DRAW_PASS large_scene=60 vertex_tint=1 objects=2 present=1 red=%u blue=%u\n",sink.red,sink.blue);
}
