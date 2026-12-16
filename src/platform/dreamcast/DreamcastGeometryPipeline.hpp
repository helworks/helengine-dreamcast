#pragma once

#include <cstdint>

namespace helengine::dreamcast {

struct Vec3 {
    float x;
    float y;
    float z;
};

struct ColorRgba {
    float r;
    float g;
    float b;
    float a;
};

struct SourceVertex {
    Vec3 position;
    ColorRgba color;
    // Model-space normal. Declared last to preserve positional meaning of existing
    // members; all positional initializers in the tree must add the trailing value.
    Vec3 normal;
    float u = 0.0f;
    float v = 0.0f;
};

struct TriangleIndex {
    std::uint16_t a;
    std::uint16_t b;
    std::uint16_t c;
};

struct MeshView {
    const SourceVertex* vertices;
    std::uint16_t vertexCount;
    const TriangleIndex* triangles;
    std::uint16_t triangleCount;
    // True only when every vertex carries an authored model-space normal.
    bool hasNormals;
    bool hasTexCoords = false;
};

// Row-major storage. Transform with cameraPoint = cameraFromModel * [x,y,z,1].
struct Matrix4x4 {
    float m[4][4];
};

struct GeometryConfig {
    float viewportWidth;
    float viewportHeight;
    float verticalFovRadians;
    float nearPlane;
    float farPlane;
};

struct ProjectedVertex {
    float x;
    float y;
    float z; // q = 1 / positive camera-space depth
    ColorRgba color;
    float u = 0.0f;
    float v = 0.0f;
};

struct ProjectedTriangle {
    ProjectedVertex vertices[3];
};

struct SpriteTexture;

struct GeometryBatch {
    std::uint16_t firstTriangle = 0;
    std::uint16_t triangleCount = 0;
    const SpriteTexture* texture = nullptr;
};

struct GeometryFrame {
    // Actual ordinary scenes top out at 2002 input triangles. Two parallel
    // near/far planes emit at most three triangles per input (6006 total).
    static constexpr std::uint16_t kMaxTriangles = 8192;
    static constexpr std::uint8_t kMaxBatches = 64; // Up to 1024 textured quads in 64-vertex meshes.
    ProjectedTriangle triangles[kMaxTriangles];
    std::uint16_t triangleCount;
    std::uint16_t rejectedTriangleCount;
    std::uint16_t clippedTriangleCount;
    std::uint16_t emittedVertexCount;
    bool overflow;
    GeometryBatch batches[kMaxBatches]{};
    std::uint8_t batchCount = 0;
};

enum class GeometryStatus : std::uint8_t {
    Ok,
    InvalidConfig,
    NonFiniteInput,
    OutputCapacityExceeded,
    InvalidMesh,
};

void resetGeometryFrame(GeometryFrame& frame) noexcept;

GeometryStatus processGeometry(const MeshView& mesh,
                               const Matrix4x4& cameraFromModel,
                               const GeometryConfig& config,
                               GeometryFrame& output) noexcept;

// Appends one validated mesh to a bounded whole-frame staging buffer. Any
// failure resets the entire output; callers never present a partial scene.
GeometryStatus appendGeometry(const MeshView& mesh,
                              const Matrix4x4& cameraFromModel,
                              const GeometryConfig& config,
                              GeometryFrame& output) noexcept;

MeshView cubeMesh() noexcept;

} // namespace helengine::dreamcast
