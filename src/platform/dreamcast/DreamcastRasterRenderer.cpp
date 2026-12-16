#include "DreamcastRasterRenderer.hpp"

#include "DreamcastOverlayValidation.hpp"
#include "DreamcastRoundedRectGeometry.hpp"
#include "DreamcastVideo.hpp"

#include <dc/pvr.h>
#include <dc/fmath.h>
#include <kos/dbglog.h>
#include <kos/timer.h>

#include <cstddef>
#include <cstring>
#include <new>
#include <utility>

namespace helengine::dreamcast {

extern "C" {
volatile DreamcastDiagnosticSnapshot helengine_dreamcast_diagnostics
    __attribute__((used)) = {
        renderer_detail::kDiagnosticMagic,
        renderer_detail::kDiagnosticVersion,
        kDiagnosticBooting,
        kDiagnosticErrorNone,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
    };
}

namespace {

static_assert(sizeof(pvr_vertex_t) == sizeof(renderer_detail::VertexPacket),
              "renderer packet must match KOS pvr_vertex_t");
static_assert(alignof(pvr_vertex_t) == alignof(renderer_detail::VertexPacket),
              "renderer packet alignment must match KOS pvr_vertex_t");

constexpr std::size_t kConservativeVertexBufferBytes = renderer_detail::kParameterBufferBytes;
constexpr std::uint32_t kLogEveryFrames = 300u;

void writeCounter(volatile std::uint32_t& low,
                  volatile std::uint32_t& high,
                  std::uint64_t value) noexcept {
    high = static_cast<std::uint32_t>(value >> 32);
    low = static_cast<std::uint32_t>(value & 0xffffffffu);
}

std::uint64_t readCounter(const volatile std::uint32_t& low,
                          const volatile std::uint32_t& high) noexcept {
    return (static_cast<std::uint64_t>(high) << 32) | low;
}

bool finite(const ColorRgba& color) noexcept {
    return std::isfinite(color.r) && std::isfinite(color.g) &&
           std::isfinite(color.b) && std::isfinite(color.a);
}

bool finite(const ProjectedVertex& vertex) noexcept {
    return std::isfinite(vertex.x) && std::isfinite(vertex.y) &&
           std::isfinite(vertex.z) && vertex.z > 0.0f && finite(vertex.color) &&
           std::isfinite(vertex.u) && std::isfinite(vertex.v);
}

bool validGeometryFrame(const GeometryFrame& geometry) noexcept {
    if (geometry.overflow || geometry.triangleCount > GeometryFrame::kMaxTriangles ||
        geometry.emittedVertexCount != geometry.triangleCount * 3u) {
        return false;
    }
    if (geometry.batchCount > GeometryFrame::kMaxBatches) return false;
    if (geometry.batchCount != 0) {
        unsigned next = 0;
        for (unsigned i = 0; i < geometry.batchCount; ++i) {
            const auto& batch = geometry.batches[i];
            if (batch.firstTriangle != next ||
                batch.triangleCount > geometry.triangleCount - next ||
                (batch.texture != nullptr && !renderer_detail::validGeometryTexture(*batch.texture)))
                return false;
            next += batch.triangleCount;
        }
        if (next != geometry.triangleCount) return false;
    }
    for (std::uint16_t i = 0; i < geometry.triangleCount; ++i) {
        for (const ProjectedVertex& vertex : geometry.triangles[i].vertices) {
            if (!finite(vertex)) {
                return false;
            }
        }
    }
    return true;
}

/// An empty overlay, shared by the diagnostic renderFrame() overloads.
constexpr AuthoredOverlayFrame kEmptyOverlayFrame{};

renderer_detail::VertexPacket makeSpriteVertexPacket(float x,
                                                     float y,
                                                     float u,
                                                     float v,
                                                     std::uint32_t argb,
                                                     bool endOfLine) noexcept {
    renderer_detail::VertexPacket packet{};
    packet.flags = endOfLine ? renderer_detail::kVertexCommandEol
                             : renderer_detail::kVertexCommand;
    packet.x = x;
    packet.y = y;
    packet.z = renderer_detail::kSpriteDepth;
    packet.u = u;
    packet.v = v;
    packet.argb = argb;
    packet.oargb = 0;
    return packet;
}

float clampUnit(float value) noexcept {
    if (!std::isfinite(value) || value <= 0.0f) {
        return 0.0f;
    }
    return value >= 1.0f ? 1.0f : value;
}

std::uint32_t toUint32(std::size_t value) noexcept {
    constexpr std::size_t kMax = 0xffffffffu;
    return static_cast<std::uint32_t>(value > kMax ? kMax : value);
}

} // namespace

namespace renderer_detail {

void resetDiagnosticSnapshot() noexcept {
    volatile DreamcastDiagnosticSnapshot& snapshot = helengine_dreamcast_diagnostics;
    snapshot.magic = kDiagnosticMagic;
    snapshot.version = kDiagnosticVersion;
    snapshot.status = kDiagnosticBooting;
    snapshot.errorCode = kDiagnosticErrorNone;
    snapshot.frameCount = 0;
    snapshot.submittedTriangles = 0;
    snapshot.submittedVertices = 0;
    snapshot.clippedTriangles = 0;
    snapshot.frameIntervalNanosecondsLow = 0;
    snapshot.frameIntervalNanosecondsHigh = 0;
    snapshot.geometryNanosecondsLow = 0;
    snapshot.geometryNanosecondsHigh = 0;
    snapshot.submissionNanosecondsLow = 0;
    snapshot.submissionNanosecondsHigh = 0;
    snapshot.waitReadyNanosecondsLow = 0;
    snapshot.waitReadyNanosecondsHigh = 0;
    snapshot.availableVramBytes = 0;
    snapshot.parameterBufferHighWaterBytes = 0;
    snapshot.shutdownResult = 0;
    snapshot.reserved = 0;
}

void setDiagnosticError(std::uint32_t errorCode) noexcept {
    helengine_dreamcast_diagnostics.errorCode = errorCode;
    helengine_dreamcast_diagnostics.status = kDiagnosticError;
}

void setDiagnosticFrameInterval(std::uint64_t nanoseconds) noexcept {
    writeCounter(helengine_dreamcast_diagnostics.frameIntervalNanosecondsLow,
                 helengine_dreamcast_diagnostics.frameIntervalNanosecondsHigh, nanoseconds);
}

void setDiagnosticGeometryTime(std::uint64_t nanoseconds) noexcept {
    writeCounter(helengine_dreamcast_diagnostics.geometryNanosecondsLow,
                 helengine_dreamcast_diagnostics.geometryNanosecondsHigh, nanoseconds);
}

void setDiagnosticShutdownResult(std::uint32_t result) noexcept {
    helengine_dreamcast_diagnostics.shutdownResult = result;
    helengine_dreamcast_diagnostics.status = kDiagnosticShutdown;
}

} // namespace renderer_detail

bool DreamcastRasterRenderer::initialize(const VideoState& video,
                                         const RendererConfig& config) noexcept {
    if (initialized_ || !video.initialized || video.width == 0 || video.height == 0) {
        return false;
    }

    // Fixed-capacity overlay workspaces are tens of KiB combined. Keep them
    // off the small KOS stack and reuse them without per-frame allocation.
    std::unique_ptr<AuthoredOverlayFrame> compatibilityOverlay(
        new (std::nothrow) AuthoredOverlayFrame());
    std::unique_ptr<RoundedRectGeometry> roundedRectScratch(
        new (std::nothrow) RoundedRectGeometry());
    if (!compatibilityOverlay || !roundedRectScratch) {
        dbglog(DBG_ERROR, "DreamcastRasterRenderer: overlay workspace allocation failed\n");
        renderer_detail::setDiagnosticError(kDiagnosticErrorRendererInitialization);
        return false;
    }

    // KOS's pvr_default_params has 512 KiB of vertex storage and enables the
    // opaque and translucent lists. Copy it, then keep those two with a small
    // bounded buffer suitable for the measured ordinary scenes: index 0 is opaque polygons and
    // index 2 is translucent polygons, which the sprite overlay draws into.
    // An enabled list that a frame never opens costs nothing beyond its bins,
    // because pvr_scene_finish() closes it with a blank header. PVR direct
    // pvr_prim() submission is used below; no DMA or store-queue calls are
    // issued by the application.
    pvr_init_params_t params = pvr_default_params;
    params.opb_sizes[0] = PVR_BINSIZE_16;
    params.opb_sizes[1] = PVR_BINSIZE_0;
    params.opb_sizes[2] = PVR_BINSIZE_16;
    params.opb_sizes[3] = PVR_BINSIZE_0;
    params.opb_sizes[4] = config.punchThroughGeometry ? PVR_BINSIZE_16 : PVR_BINSIZE_0;
    params.vertex_buf_size = static_cast<int>(kConservativeVertexBufferBytes);
    params.dma_enabled = 0;
    params.fsaa_enabled = 0;
    // Translucent autosorting reorders the list by depth. Every sprite carries
    // the same constant 1/w, so autosorting could only pick an arbitrary order
    // among them; disabling it makes the hardware honor submission order,
    // which is what a painter's-order overlay needs. This affects the
    // translucent list only, never the opaque geometry pass.
    params.autosort_disabled = 1;
    params.opb_overflow_count = 1;
    params.vbuf_doublebuf_disabled = 0;

    if (pvr_init(&params) != 0) {
        dbglog(DBG_ERROR, "DreamcastRasterRenderer: pvr_init failed\n");
        renderer_detail::setDiagnosticError(kDiagnosticErrorRendererInitialization);
        return false;
    }

    pvr_set_bg_color(0.015f, 0.020f, 0.040f);

    pvr_poly_cxt_t context{};
    pvr_poly_cxt_col(&context, config.punchThroughGeometry ? PVR_LIST_PT_POLY : PVR_LIST_OP_POLY);
    // The geometry pipeline flips pixel Y. A fixed pose proves that the near
    // -Z green face is the counterclockwise screen winding for KOS; use
    // PVR_CULLING_CCW to cull the opposite back-facing winding. Diagnostics
    // can disable only culling.
    context.gen.culling =
        config.disableCulling
            ? PVR_CULLING_NONE
            : (config.frontFaceWinding ==
                       renderer_detail::CullWinding::CounterClockwise
                   ? PVR_CULLING_CCW
                   : PVR_CULLING_CW);
    context.gen.shading = PVR_SHADE_GOURAUD;
    context.gen.clip_mode = PVR_USERCLIP_DISABLE;
    context.gen.specular = false;
    context.gen.fog_type = PVR_FOG_DISABLE;
    context.gen.color_clamp = false;
    context.gen.alpha = false;
    context.fmt.color = PVR_CLRFMT_ARGBPACKED;
    context.fmt.uv = false;
    context.fmt.modifier = false;
    context.depth.comparison = PVR_DEPTHCMP_GREATER;
    context.depth.write = PVR_DEPTHWRITE_ENABLE;
    context.blend.src = PVR_BLEND_ONE;
    context.blend.dst = PVR_BLEND_ZERO;
    context.blend.src_enable = false;
    context.blend.dst_enable = false;
    context.txr.enable = false;

    // pvr_poly_hdr_t is a 32-byte cache-line object and pvr_poly_compile()
    // allocates/writes its cache line. Clear the complete storage first, then
    // compile one immutable opaque header for every frame.
    std::memset(cachedHeader_, 0, sizeof(cachedHeader_));
    pvr_poly_compile(reinterpret_cast<pvr_poly_hdr_t*>(cachedHeader_), &context);

    config_ = config;
    compatibilityOverlay_ = std::move(compatibilityOverlay);
    roundedRectScratch_ = std::move(roundedRectScratch);
    diagnostics_ = RendererDiagnostics{};
    frameCounter_ = 0;
    initialized_ = true;
    dbglog(DBG_INFO, "DreamcastRasterRenderer: PVR initialized (%ux%u, culling=%s)\n",
           static_cast<unsigned>(video.width), static_cast<unsigned>(video.height),
           config.disableCulling
               ? "off"
               : (config.frontFaceWinding == renderer_detail::CullWinding::CounterClockwise
                      ? "ccw"
                      : "cw"));
    return true;
}

bool DreamcastRasterRenderer::renderFrame(const GeometryFrame& geometry) noexcept {
    return renderFrame(geometry, kEmptyOverlayFrame, kDiagnosticClearColor);
}

bool DreamcastRasterRenderer::renderFrame(const GeometryFrame& geometry,
                                          const ColorRgba& clearColor) noexcept {
    return renderFrame(geometry, kEmptyOverlayFrame, clearColor);
}

bool DreamcastRasterRenderer::submitTexturedQuad(const AuthoredSpriteState& sprite) noexcept {
        const SpriteTexture& texture = *static_cast<const SpriteTexture*>(sprite.texture);

        // Every sprite binds its own texture, so unlike the opaque pass there
        // is no header that can be cached: one context is built and compiled
        // per sprite, per frame.
        pvr_poly_cxt_t context{};
        pvr_poly_cxt_txr(&context, PVR_LIST_TR_POLY,
                         static_cast<int>(texture.textureFormat),
                         static_cast<int>(texture.paddedSide),
                         static_cast<int>(texture.paddedSide), texture.vram,
                         PVR_FILTER_BILINEAR);
        // pvr_poly_cxt_txr() already picks the translucent defaults this pass
        // wants: gen.alpha on, SRCALPHA/INVSRCALPHA blending, MODULATEALPHA so
        // the tint scales the texel including its alpha, and texture alpha
        // enabled. Only the overlay-specific state is overridden here.
        //
        // Culling is off because a sprite is an axis-aligned screen-space quad
        // whose winding is a property of the emitted corner order, not of any
        // authored face; the opaque pass's winding choice must not reach it.
        context.gen.culling = PVR_CULLING_NONE;
        context.gen.clip_mode = PVR_USERCLIP_DISABLE;
        // Always pass: an overlay is on top of the scene whatever the depth
        // buffer holds. PVR_DEPTHWRITE_DISABLE is 1, not 0 - the compiled bit
        // is "disable depth writes" - so this leaves the 3D depth buffer
        // untouched and keeps sprites from depth-fighting each other.
        context.depth.comparison = PVR_DEPTHCMP_ALWAYS;
        context.depth.write = PVR_DEPTHWRITE_DISABLE;
        // The authored source rectangle is normalized against the padded
        // square, so U and V stay inside [0,1]; clamping keeps a corner that
        // lands exactly on 1.0 from wrapping back onto the opposite edge.
        context.txr.uv_clamp = PVR_UVCLAMP_UV;
        context.txr.mipmap = texture.mipmaps ? PVR_MIPMAP_ENABLE : PVR_MIPMAP_DISABLE;
        const bool bump = ((texture.textureFormat >> 27) & 7u) == 4;
        if (bump) context.gen.specular = PVR_SPECULAR_ENABLE;

        // pvr_poly_hdr_t is a 32-byte cache-line-aligned type, which is what
        // pvr_poly_compile() needs: it allocates the destination's cache line
        // outright rather than reading it. Compiling into the real type rather
        // than a byte buffer is what guarantees that alignment on the stack.
        pvr_poly_hdr_t header{};
        pvr_poly_compile(&header, &context);
        if (pvr_prim(&header, sizeof(header)) != 0) {
            return false;
        }

        const float left = sprite.destinationX;
        const float top = sprite.destinationY;
        const float xx = sprite.destinationWidth * sprite.rotationCos;
        const float xy = sprite.destinationWidth * sprite.rotationSin;
        const float yx = -sprite.destinationHeight * sprite.rotationSin;
        const float yy = sprite.destinationHeight * sprite.rotationCos;
        const std::uint32_t tint = renderer_detail::packColor(sprite.tint);
        // Four vertices as one strip: top-left, top-right, bottom-left,
        // bottom-right. That is the two triangles of the quad.
        const float x[4] = {left, left + xx, left + yx, left + xx + yx};
        const float y[4] = {top, top + xy, top + yy, top + xy + yy};
        const float* cornerX = sprite.hasResolvedCorners ? sprite.cornerX : x;
        const float* cornerY = sprite.hasResolvedCorners ? sprite.cornerY : y;
        renderer_detail::VertexPacket corners[4] = {
            makeSpriteVertexPacket(cornerX[0], cornerY[0], sprite.sourceU0, sprite.sourceV0, tint, false),
            makeSpriteVertexPacket(cornerX[1], cornerY[1], sprite.sourceU1, sprite.sourceV0, tint, false),
            makeSpriteVertexPacket(cornerX[2], cornerY[2], sprite.sourceU0, sprite.sourceV1, tint, false),
            makeSpriteVertexPacket(cornerX[3], cornerY[3], sprite.sourceU1, sprite.sourceV1, tint, true),
        };
        for (renderer_detail::VertexPacket& corner : corners) {
            // Standalone bump sprites use a frontal light; material-controlled multi-pass lighting is separate.
            if (bump) corner.oargb = pvr_pack_bump(1.0f, 1.57079632679f, 0.0f);
            if (pvr_prim(&corner, sizeof(corner)) != 0) {
                return false;
            }
        }
    return true;
}

bool DreamcastRasterRenderer::submitGlyphQuad(const AuthoredGlyphState& glyph) noexcept {
    const AuthoredSpriteState quad{glyph.destinationX, glyph.destinationY,
                                   glyph.destinationWidth, glyph.destinationHeight,
                                   glyph.sourceU0, glyph.sourceV0, glyph.sourceU1,
                                   glyph.sourceV1, glyph.texture, glyph.tint};
    return submitTexturedQuad(quad);
}

bool DreamcastRasterRenderer::submitRoundedRect(const AuthoredRoundedRectState& rect) noexcept {
    if (!roundedRectScratch_ ||
        tessellateRoundedRect(rect, *roundedRectScratch_) != RoundedRectGeometryStatus::Ok) {
        return false;
    }
    const RoundedRectGeometry& mesh = *roundedRectScratch_;
    pvr_poly_cxt_t context{};
    pvr_poly_cxt_col(&context, PVR_LIST_TR_POLY);
    context.gen.culling = PVR_CULLING_NONE;
    context.gen.clip_mode = PVR_USERCLIP_DISABLE;
    context.gen.alpha = true;
    context.depth.comparison = PVR_DEPTHCMP_ALWAYS;
    context.depth.write = PVR_DEPTHWRITE_DISABLE;
    pvr_poly_hdr_t header{};
    pvr_poly_compile(&header, &context);
    if (pvr_prim(&header, sizeof(header)) != 0) return false;
    for (std::uint16_t i = 0; i < mesh.triangleCount; ++i) {
        const RoundedRectTriangle& triangle = mesh.triangles[i];
        for (std::uint8_t vertex = 0; vertex < 3; ++vertex) {
            const RoundedRectVertex& source = triangle.vertices[vertex];
            renderer_detail::VertexPacket packet{};
            packet.flags = vertex == 2 ? renderer_detail::kVertexCommandEol
                                       : renderer_detail::kVertexCommand;
            packet.x = source.x;
            packet.y = source.y;
            packet.z = renderer_detail::kSpriteDepth;
            packet.u = packet.v = 0.0f;
            packet.argb = renderer_detail::packColor(source.color);
            packet.oargb = 0;
            if (pvr_prim(&packet, sizeof(packet)) != 0) return false;
        }
    }
    return true;
}

bool DreamcastRasterRenderer::submitOverlay(const AuthoredOverlayFrame& overlay) noexcept {
    for (std::uint16_t i = 0; i < overlay.orderCount; ++i) {
        const AuthoredOverlayOrder& item = overlay.order[i];
        bool submitted = false;
        switch (item.kind) {
        case AuthoredOverlayKind::Sprite:
            submitted = submitTexturedQuad(overlay.sprites.sprites[item.index]);
            break;
        case AuthoredOverlayKind::RoundedRect:
            submitted = submitRoundedRect(overlay.roundedRects[item.index]);
            break;
        case AuthoredOverlayKind::Glyph:
            submitted = submitGlyphQuad(overlay.glyphs[item.index]);
            break;
        }
        if (!submitted) return false;
    }
    return true;
}

bool DreamcastRasterRenderer::waitIdle() noexcept {
    if (!initialized_) {
        return true;
    }
    bool ok = true;
    if (pvr_wait_ready() != 0) {
        dbglog(DBG_WARNING, "DreamcastRasterRenderer: idle ready drain timed out\n");
        ok = false;
    }
    if (pvr_wait_render_done() != 0) {
        dbglog(DBG_WARNING, "DreamcastRasterRenderer: idle render drain timed out\n");
        ok = false;
    }
    return ok;
}

bool DreamcastRasterRenderer::renderFrame(const GeometryFrame& geometry,
                                          const SpriteFrame& sprites,
                                          const ColorRgba& clearColor) noexcept {
    if (sprites.spriteCount > kMaxSprites) {
        renderer_detail::setDiagnosticError(kDiagnosticErrorSubmission);
        return false;
    }

    if (!compatibilityOverlay_) {
        renderer_detail::setDiagnosticError(kDiagnosticErrorSubmission);
        return false;
    }
    compatibilityOverlay_->sprites.spriteCount = 0;
    compatibilityOverlay_->roundedRectCount = 0;
    compatibilityOverlay_->glyphCount = 0;
    compatibilityOverlay_->orderCount = 0;
    compatibilityOverlay_->sprites = sprites;
    compatibilityOverlay_->orderCount = sprites.spriteCount;
    for (std::uint16_t i = 0; i < sprites.spriteCount; ++i)
        compatibilityOverlay_->order[i] = {AuthoredOverlayKind::Sprite, static_cast<std::uint8_t>(i)};
    return renderFrame(geometry, *compatibilityOverlay_, clearColor);
}

bool DreamcastRasterRenderer::renderFrame(const GeometryFrame& geometry,
                                          const AuthoredOverlayFrame& overlay,
                                          const ColorRgba& clearColor) noexcept {
    if (!initialized_ || !validGeometryFrame(geometry) ||
        !renderer_detail::validOverlayFrame(overlay) || !finite(clearColor) ||
        !renderer_detail::fitsParameterBuffer(geometry, overlay) ||
        helengine_dreamcast_diagnostics.errorCode != kDiagnosticErrorNone) {
        renderer_detail::setDiagnosticError(kDiagnosticErrorSubmission);
        return false;
    }

    // Validate the entire frame before opening a scene. This guarantees that a
    // malformed pointer/index result can never leave a partially submitted TA
    // scene. The geometry pipeline already stages atomically; this is the native
    // boundary check for diagnostics and future callers.
    const std::uint64_t frameStart = timer_ns_gettime64();
    const std::uint64_t waitStart = frameStart;
    if (pvr_wait_ready() != 0) {
        dbglog(DBG_ERROR, "DreamcastRasterRenderer: pvr_wait_ready failed\n");
        renderer_detail::setDiagnosticError(kDiagnosticErrorSubmission);
        return false;
    }
    const std::uint64_t waitEnd = timer_ns_gettime64();
    const std::uint64_t submissionStart = waitEnd;

    // The background color is the authored clear for this frame. It is set
    // after wait-ready so it cannot apply to a scene that is still rendering.
    pvr_set_bg_color(clampUnit(clearColor.r), clampUnit(clearColor.g), clampUnit(clearColor.b));
    pvr_scene_begin();
    bool sceneStarted = true;
    const auto geometryList = config_.punchThroughGeometry ? PVR_LIST_PT_POLY : PVR_LIST_OP_POLY;
    if (pvr_list_begin(geometryList) != 0) {
        dbglog(DBG_ERROR, "DreamcastRasterRenderer: pvr_list_begin failed\n");
        pvr_scene_finish();
        renderer_detail::setDiagnosticError(kDiagnosticErrorSubmission);
        return false;
    }
    bool listStarted = true;

    bool ok = true;
    const unsigned batches = geometry.batchCount == 0 ? 1 : geometry.batchCount;
    for (unsigned order = 0; ok && order < batches; ++order) {
        const unsigned batchIndex = config_.reverseTriangleOrder ? batches - order - 1 : order;
        const GeometryBatch batch = geometry.batchCount == 0
            ? GeometryBatch{0, geometry.triangleCount, nullptr} : geometry.batches[batchIndex];
        if (batch.triangleCount == 0) continue;
        const SpriteTexture* texture = batch.texture;
        alignas(32) pvr_poly_hdr_t header{};
        if (texture != nullptr) {
            pvr_poly_cxt_t context{};
            pvr_poly_cxt_txr(&context, geometryList, static_cast<int>(texture->textureFormat),
                             texture->paddedSide, texture->paddedSide, texture->vram,
                             PVR_FILTER_BILINEAR);
            context.gen.culling = config_.disableCulling ? PVR_CULLING_NONE :
                (config_.frontFaceWinding == renderer_detail::CullWinding::CounterClockwise
                     ? PVR_CULLING_CCW : PVR_CULLING_CW);
            context.gen.shading = PVR_SHADE_GOURAUD;
            context.gen.clip_mode = PVR_USERCLIP_DISABLE;
            context.gen.specular = false;
            context.gen.fog_type = PVR_FOG_DISABLE;
            context.gen.color_clamp = false;
            context.gen.alpha = config_.punchThroughGeometry;
            context.fmt.color = PVR_CLRFMT_ARGBPACKED;
            context.fmt.uv = false; // 32-bit floating UV, matching VertexPacket.
            context.fmt.modifier = false;
            context.depth.comparison = PVR_DEPTHCMP_GREATER;
            context.depth.write = PVR_DEPTHWRITE_ENABLE;
            context.blend.src = PVR_BLEND_ONE;
            context.blend.dst = PVR_BLEND_ZERO;
            context.blend.src_enable = false;
            context.blend.dst_enable = false;
            context.txr.alpha = false;
            // KOS encodes txr.alpha as "ignore texture alpha". Keep it clear.
            context.txr.env = config_.punchThroughGeometry ? PVR_TXRENV_MODULATEALPHA : PVR_TXRENV_MODULATE;
            context.txr.mipmap = texture->mipmaps ? PVR_MIPMAP_ENABLE : PVR_MIPMAP_DISABLE;
            pvr_poly_compile(&header, &context);
            ok = pvr_prim(&header, sizeof(header)) == 0;
        } else {
            ok = pvr_prim(cachedHeader_, sizeof(cachedHeader_)) == 0;
        }
        const float scaleU = texture == nullptr ? 1.0f :
            static_cast<float>(texture->usedWidth) / texture->paddedSide;
        const float scaleV = texture == nullptr ? 1.0f :
            static_cast<float>(texture->usedHeight) / texture->paddedSide;
        for (unsigned ordinal = 0; ok && ordinal < batch.triangleCount; ++ordinal) {
            const unsigned triangleIndex = batch.firstTriangle +
                (config_.reverseTriangleOrder ? batch.triangleCount - ordinal - 1 : ordinal);
            const ProjectedTriangle& triangle = geometry.triangles[triangleIndex];
            for (std::uint8_t vertexIndex = 0; vertexIndex < 3; ++vertexIndex) {
                auto packet = renderer_detail::makeVertexPacket(
                    triangle.vertices[vertexIndex], vertexIndex == 2);
                packet.u *= scaleU;
                packet.v *= scaleV;
                if (pvr_prim(&packet, sizeof(packet)) != 0) {
                    ok = false;
                    break;
                }
            }
        }
    }

    if (listStarted && pvr_list_finish() != 0) {
        ok = false;
    }
    listStarted = false;

    // The ordered 2D overlay is a second list inside the same scene. It is opened
    // only when there is something to draw: an empty pass would still cost a
    // list registration for nothing.
    if (ok && overlay.orderCount != 0) {
        if (pvr_list_begin(PVR_LIST_TR_POLY) != 0) {
            dbglog(DBG_ERROR, "DreamcastRasterRenderer: translucent pvr_list_begin failed\n");
            ok = false;
        } else {
            ok = submitOverlay(overlay);
            if (pvr_list_finish() != 0) {
                ok = false;
            }
        }
    }

    if (sceneStarted && pvr_scene_finish() != 0) {
        ok = false;
    }
    sceneStarted = false;
    if (!ok) {
        dbglog(DBG_ERROR, "DreamcastRasterRenderer: scene submission failed\n");
        renderer_detail::setDiagnosticError(kDiagnosticErrorSubmission);
        return false;
    }

    const std::uint64_t frameEnd = timer_ns_gettime64();
    pvr_stats_t stats{};
    const bool statsValid = pvr_get_stats(&stats) == 0;
    if (statsValid) {
        diagnostics_.parameterBufferHighWaterBytes = toUint32(stats.vtx_buffer_used_max);
    }
    diagnostics_.submittedTriangles = geometry.triangleCount;
    diagnostics_.submittedVertices = geometry.emittedVertexCount;
    diagnostics_.clippedTriangles = geometry.clippedTriangleCount;
    diagnostics_.waitReadyNanoseconds = waitEnd - waitStart;
    diagnostics_.lastFrameNanoseconds = frameEnd - frameStart;
    diagnostics_.availableVramBytes = toUint32(pvr_mem_available());
    writeCounter(helengine_dreamcast_diagnostics.submissionNanosecondsLow,
                 helengine_dreamcast_diagnostics.submissionNanosecondsHigh,
                 frameEnd - submissionStart);
    writeCounter(helengine_dreamcast_diagnostics.waitReadyNanosecondsLow,
                 helengine_dreamcast_diagnostics.waitReadyNanosecondsHigh,
                 diagnostics_.waitReadyNanoseconds);
    helengine_dreamcast_diagnostics.frameCount = frameCounter_ + 1;
    helengine_dreamcast_diagnostics.submittedTriangles = geometry.triangleCount;
    helengine_dreamcast_diagnostics.submittedVertices = geometry.emittedVertexCount;
    helengine_dreamcast_diagnostics.clippedTriangles = geometry.clippedTriangleCount;
    helengine_dreamcast_diagnostics.availableVramBytes = diagnostics_.availableVramBytes;
    helengine_dreamcast_diagnostics.parameterBufferHighWaterBytes =
        diagnostics_.parameterBufferHighWaterBytes;
    helengine_dreamcast_diagnostics.status = kDiagnosticFrame;
    ++frameCounter_;
    if (frameCounter_ == 1) {
        dbglog(DBG_INFO, "DreamcastRasterRenderer: first submission (%u triangles)\n",
               static_cast<unsigned>(geometry.triangleCount));
    } else if (frameCounter_ % kLogEveryFrames == 0) {
        const std::uint64_t snapshotFrameInterval = readCounter(
            helengine_dreamcast_diagnostics.frameIntervalNanosecondsLow,
            helengine_dreamcast_diagnostics.frameIntervalNanosecondsHigh);
        const std::uint64_t snapshotGeometry = readCounter(
            helengine_dreamcast_diagnostics.geometryNanosecondsLow,
            helengine_dreamcast_diagnostics.geometryNanosecondsHigh);
        const std::uint64_t snapshotSubmission = readCounter(
            helengine_dreamcast_diagnostics.submissionNanosecondsLow,
            helengine_dreamcast_diagnostics.submissionNanosecondsHigh);
        const std::uint64_t kosFrameMilliseconds =
            statsValid ? stats.frame_last_time / 1000000u : 0u;
        const std::uint64_t registrationMilliseconds =
            statsValid ? stats.reg_last_time / 1000000u : 0u;
        const std::uint64_t renderingMilliseconds =
            statsValid ? stats.rnd_last_time / 1000000u : 0u;
        dbglog(DBG_INFO,
               "DreamcastRasterRenderer: frame=%u tris=%u verts=%u clipped=%u "
               "wall_ms=%llu interval_ms=%llu geometry_ms=%llu submission_ms=%llu "
               "wait_ms=%llu kos_frame_ms=%llu reg_ms=%llu render_ms=%llu vram=%u "
               "param_high=%u\n",
               static_cast<unsigned>(frameCounter_),
               static_cast<unsigned>(diagnostics_.submittedTriangles),
               static_cast<unsigned>(diagnostics_.submittedVertices),
               static_cast<unsigned>(diagnostics_.clippedTriangles),
               static_cast<unsigned long long>(diagnostics_.lastFrameNanoseconds / 1000000u),
               static_cast<unsigned long long>(snapshotFrameInterval / 1000000u),
               static_cast<unsigned long long>(snapshotGeometry / 1000000u),
               static_cast<unsigned long long>(snapshotSubmission / 1000000u),
               static_cast<unsigned long long>(diagnostics_.waitReadyNanoseconds / 1000000u),
               static_cast<unsigned long long>(kosFrameMilliseconds),
               static_cast<unsigned long long>(registrationMilliseconds),
               static_cast<unsigned long long>(renderingMilliseconds),
               static_cast<unsigned>(diagnostics_.availableVramBytes),
               static_cast<unsigned>(diagnostics_.parameterBufferHighWaterBytes));
    }
    return true;
}

RendererDiagnostics DreamcastRasterRenderer::diagnostics() const noexcept {
    return diagnostics_;
}

void DreamcastRasterRenderer::shutdown() noexcept {
    if (!initialized_) {
        return;
    }
    // The scene has already been closed by renderFrame(). Drain both the
    // renderer completion and TA readiness paths before pvr_shutdown().
    if (pvr_wait_render_done() != 0) {
        dbglog(DBG_WARNING, "DreamcastRasterRenderer: render drain timed out\n");
    }
    if (pvr_wait_ready() != 0) {
        dbglog(DBG_WARNING, "DreamcastRasterRenderer: ready drain timed out\n");
    }
    if (pvr_shutdown() != 0) {
        dbglog(DBG_ERROR, "DreamcastRasterRenderer: pvr_shutdown failed\n");
    }
    initialized_ = false;
}

} // namespace helengine::dreamcast
