#include "DreamcastAuthoredFrame.hpp"

#include <cmath>

namespace helengine::dreamcast {
namespace {

constexpr float kViewportEpsilon = 1.0e-6f;

// A destination rectangle edge is rejected once it strays this many viewport
// widths/heights away from the viewport. This is a sanity bound, not a clip:
// it exists to exclude values that cannot be real screen coordinates (for
// example ones that overflow to infinity once the raster stage adds width to
// x), not to reject legitimate off-screen sprites.
constexpr float kSpriteDestinationBoundsMultiple = 16.0f;

bool finite(float value) noexcept {
    return std::isfinite(value);
}

bool finiteColor(const ColorRgba& color) noexcept {
    return finite(color.r) && finite(color.g) && finite(color.b) && finite(color.a);
}

bool approximately(float left, float right) noexcept {
    return std::fabs(left - right) <= kViewportEpsilon;
}

bool fullViewport(const AuthoredViewport& viewport) noexcept {
    return approximately(viewport.x, 0.0f) && approximately(viewport.y, 0.0f) &&
           approximately(viewport.width, 1.0f) && approximately(viewport.height, 1.0f);
}

bool finiteVec3(const Vec3& value) noexcept {
    return finite(value.x) && finite(value.y) && finite(value.z);
}

float clampUnit(float value) noexcept {
    if (!std::isfinite(value) || value <= 0.0f) {
        return 0.0f;
    }
    return value >= 1.0f ? 1.0f : value;
}

} // namespace

const char* authoredFrameStatusName(AuthoredFrameStatus status) noexcept {
    switch (status) {
    case AuthoredFrameStatus::Ok:
        return "ok";
    case AuthoredFrameStatus::NotStarted:
        return "frame-not-started";
    case AuthoredFrameStatus::NoCamera:
        return "no-camera";
    case AuthoredFrameStatus::MultipleCameras:
        return "multiple-cameras";
    case AuthoredFrameStatus::InvalidCamera:
        return "invalid-camera";
    case AuthoredFrameStatus::InvalidCameraTransform:
        return "invalid-camera-transform";
    case AuthoredFrameStatus::InvalidClear:
        return "invalid-clear-settings";
    case AuthoredFrameStatus::NoDrawable:
        return "no-drawable";
    case AuthoredFrameStatus::MultipleDrawables:
        return "multiple-drawables";
    case AuthoredFrameStatus::InvalidMesh:
        return "invalid-mesh";
    case AuthoredFrameStatus::InvalidMaterial:
        return "invalid-material";
    case AuthoredFrameStatus::InvalidModelTransform:
        return "invalid-model-transform";
    case AuthoredFrameStatus::TooManyDirectionalLights:
        return "too-many-directional-lights";
    case AuthoredFrameStatus::InvalidLight:
        return "invalid-light";
    case AuthoredFrameStatus::LitMeshWithoutNormals:
        return "lit-mesh-without-normals";
    case AuthoredFrameStatus::GeometryFailed:
        return "geometry-failed";
    case AuthoredFrameStatus::PresentFailed:
        return "present-failed";
    case AuthoredFrameStatus::TooManySprites:
        return "too-many-sprites";
    case AuthoredFrameStatus::TooManyRoundedRects:
        return "too-many-rounded-rects";
    case AuthoredFrameStatus::TooManyGlyphs:
        return "too-many-glyphs";
    case AuthoredFrameStatus::TooManyOverlaySubmissions:
        return "too-many-overlay-submissions";
    case AuthoredFrameStatus::InvalidSprite:
        return "invalid-sprite";
    case AuthoredFrameStatus::InvalidRoundedRect:
        return "invalid-rounded-rect";
    case AuthoredFrameStatus::InvalidGlyph:
        return "invalid-glyph";
    case AuthoredFrameStatus::TooManyDrawables:
        return "drawable-capacity-exceeded";
    case AuthoredFrameStatus::InvalidViewport:
        return "invalid-viewport";
    }
    return "unknown";
}

AuthoredFrameAssembler::AuthoredFrameAssembler()
    : frame_(new GeometryFrame()), coloredVertices_(new SourceVertex[kMaxVertices]()),
      drawables_(new AuthoredDrawState[GeometryFrame::kMaxBatches]()),
      overlay_(new AuthoredOverlayFrame()) {
    resetGeometryFrame(*frame_);
}

void AuthoredFrameAssembler::begin(float viewportWidth, float viewportHeight) noexcept {
    viewportWidth_ = viewportWidth;
    viewportHeight_ = viewportHeight;
    // Computed once, here, where the raw dimensions enter the assembler.
    // Every later consumer of viewportWidth_/viewportHeight_ (the sprite
    // destination bound and present()'s geometry projection) trusts this
    // flag instead of re-deriving its own notion of "sane"; a zero,
    // negative, NaN or infinite viewport is never a real screen size.
    viewportValid_ = finite(viewportWidth) && finite(viewportHeight) &&
                     viewportWidth > 0.0f && viewportHeight > 0.0f;
    began_ = true;
    cameraValid_ = false;
    drawableValid_ = false;
    firstFailure_ = AuthoredFrameStatus::Ok;
    summary_ = AuthoredFrameSummary{};
    lights_ = AuthoredLightState{};
    overlay_->sprites.spriteCount = 0;
    overlay_->roundedRectCount = 0;
    overlay_->glyphCount = 0;
    overlay_->orderCount = 0;
    resetGeometryFrame(*frame_);
}

AuthoredFrameStatus AuthoredFrameAssembler::presentEmptyTransition(IAuthoredFrameSink& sink,
                                                                 const ColorRgba& clearColor) noexcept {
    if (!began_) return AuthoredFrameStatus::NotStarted;
    if (!viewportValid_) return AuthoredFrameStatus::InvalidViewport;
    if (!finiteColor(clearColor)) return AuthoredFrameStatus::InvalidClear;
    if (firstFailure_ != AuthoredFrameStatus::Ok) return firstFailure_;
    // Engine-owned screen overlays remain valid while a transition has no camera. Each
    // primitive already passed addRoundedRect/addGlyph validation and the failure latch.
    if (summary_.cameraCount || summary_.drawableCount)
        return AuthoredFrameStatus::InvalidCamera;
    summary_.clearColor=clearColor;
    began_=false;
    return sink.present(*frame_,*overlay_,clearColor)?AuthoredFrameStatus::Ok:AuthoredFrameStatus::PresentFailed;
}

AuthoredFrameStatus AuthoredFrameAssembler::setCamera(const AuthoredCameraState& camera) noexcept {
    const auto fail = [this](AuthoredFrameStatus status) noexcept {
        if (firstFailure_ == AuthoredFrameStatus::Ok) {
            firstFailure_ = status;
        }
        return status;
    };
    if (!began_) {
        return fail(AuthoredFrameStatus::NotStarted);
    }
    if (summary_.cameraCount != 0) {
        ++summary_.cameraCount;
        return fail(AuthoredFrameStatus::MultipleCameras);
    }
    summary_.cameraCount = 1;
    if (camera.hasRenderTarget || !finite(camera.nearPlane) || !finite(camera.farPlane) ||
        camera.nearPlane <= 0.0f || camera.farPlane <= camera.nearPlane ||
        !finite(camera.verticalFovRadians) ||
        camera.verticalFovRadians < kMinimumVerticalFovRadians ||
        camera.verticalFovRadians > kMaximumVerticalFovRadians ||
        !finite(camera.viewport.x) || !finite(camera.viewport.y) ||
        !finite(camera.viewport.width) || !finite(camera.viewport.height) ||
        !fullViewport(camera.viewport)) {
        return fail(AuthoredFrameStatus::InvalidCamera);
    }
    // PVR has no stencil attachment. Clearing the absent attachment is harmless;
    // Core cameras enable all clear flags by default on every platform.
    if (!camera.clearColorEnabled ||
        !finiteColor(camera.clearColor)) {
        return fail(AuthoredFrameStatus::InvalidClear);
    }
    if (!validateRigidCameraTransform(camera.worldFromCamera)) {
        return fail(AuthoredFrameStatus::InvalidCameraTransform);
    }
    camera_ = camera;
    summary_.clearColor = camera.clearColor;
    cameraValid_ = true;
    return AuthoredFrameStatus::Ok;
}

AuthoredFrameStatus AuthoredFrameAssembler::setLights(const AuthoredLightState& lights) noexcept {
    const auto fail = [this](AuthoredFrameStatus status) noexcept {
        if (firstFailure_ == AuthoredFrameStatus::Ok) {
            firstFailure_ = status;
        }
        return status;
    };
    if (!began_) {
        return fail(AuthoredFrameStatus::NotStarted);
    }
    if (lights.directionalCount > kMaxDirectionalLights) {
        return fail(AuthoredFrameStatus::TooManyDirectionalLights);
    }
    if (!finiteColor(lights.ambient)) {
        return fail(AuthoredFrameStatus::InvalidLight);
    }
    for (std::uint8_t index = 0; index < lights.directionalCount; ++index) {
        const AuthoredDirectionalLight& light = lights.directional[index];
        const float lengthSquared = light.direction.x * light.direction.x +
                                    light.direction.y * light.direction.y +
                                    light.direction.z * light.direction.z;
        if (!finiteColor(light.color) || !finiteVec3(light.direction) || lengthSquared <= 1.0e-8f) {
            return fail(AuthoredFrameStatus::InvalidLight);
        }
    }
    lights_ = lights;
    summary_.directionalLightCount = lights.directionalCount;
    return AuthoredFrameStatus::Ok;
}

AuthoredFrameStatus AuthoredFrameAssembler::addDrawable(const AuthoredDrawState& drawable) noexcept {
    const auto fail = [this](AuthoredFrameStatus status) noexcept {
        if (firstFailure_ == AuthoredFrameStatus::Ok) {
            firstFailure_ = status;
        }
        return status;
    };
    if (!began_) {
        return fail(AuthoredFrameStatus::NotStarted);
    }
    if (summary_.drawableCount >= GeometryFrame::kMaxBatches) {
        if (summary_.drawableCount != 255u) ++summary_.drawableCount;
        return fail(AuthoredFrameStatus::TooManyDrawables);
    }
    const unsigned slot = summary_.drawableCount++;
    if (drawable.mesh.vertices == nullptr || drawable.mesh.triangles == nullptr ||
        drawable.mesh.vertexCount == 0 || drawable.mesh.vertexCount > kMaxVertices ||
        drawable.mesh.triangleCount == 0) {
        return fail(AuthoredFrameStatus::InvalidMesh);
    }
    if (!drawable.hasMaterial || !finiteColor(drawable.materialColor) ||
        (drawable.texture != nullptr && !drawable.mesh.hasTexCoords)) {
        return fail(AuthoredFrameStatus::InvalidMaterial);
    }
    if (!validateModelTransform(drawable.worldFromModel)) {
        return fail(AuthoredFrameStatus::InvalidModelTransform);
    }
    if (drawable.lit && !drawable.mesh.hasNormals) {
        return fail(AuthoredFrameStatus::LitMeshWithoutNormals);
    }
    summary_.lit = summary_.lit || drawable.lit;
    // Borrow model storage for this frame; material/transform state is copied.
    // Scratch vertices are prepared per mesh at present(), never aliased by
    // multiple stored draws, and projected triangles remain in one global frame.
    drawables_[slot] = drawable;
    drawableValid_ = true;
    return AuthoredFrameStatus::Ok;
}

AuthoredFrameStatus AuthoredFrameAssembler::addSprite(const AuthoredSpriteState& sprite) noexcept {
    const auto fail = [this](AuthoredFrameStatus status) noexcept {
        if (firstFailure_ == AuthoredFrameStatus::Ok) {
            firstFailure_ = status;
        }
        return status;
    };
    if (!began_) {
        return fail(AuthoredFrameStatus::NotStarted);
    }
    if (overlay_->orderCount >= kMaxOverlaySubmissions) {
        return fail(AuthoredFrameStatus::TooManyOverlaySubmissions);
    }
    // The bounds check happens before any write, as in setLights. Unlike
    // setLights, which tracks no count on overflow, this mirrors how
    // setCamera/addDrawable report a cardinality violation: the summary
    // count is pinned at exactly one past the maximum, not incremented again
    // on every further overflowing call.
    if (overlay_->sprites.spriteCount >= kMaxSprites) {
        summary_.spriteCount = kMaxSprites + 1;
        return fail(AuthoredFrameStatus::TooManySprites);
    }
    if (!finite(sprite.destinationX) || !finite(sprite.destinationY) ||
        !finite(sprite.destinationWidth) || !finite(sprite.destinationHeight) ||
        !finite(sprite.sourceU0) || !finite(sprite.sourceV0) || !finite(sprite.sourceU1) ||
        !finite(sprite.sourceV1) || !finiteColor(sprite.tint) ||
        !finite(sprite.rotationCos) || !finite(sprite.rotationSin) ||
        (!sprite.hasResolvedCorners && (sprite.destinationWidth <= 0.0f || sprite.destinationHeight <= 0.0f)) ||
        sprite.texture == nullptr ||
        sprite.sourceU0 < 0.0f || sprite.sourceU0 > 1.0f ||
        sprite.sourceV0 < 0.0f || sprite.sourceV0 > 1.0f ||
        sprite.sourceU1 < 0.0f || sprite.sourceU1 > 1.0f ||
        sprite.sourceV1 < 0.0f || sprite.sourceV1 > 1.0f ||
        sprite.sourceU1 <= sprite.sourceU0 || sprite.sourceV1 <= sprite.sourceV0) {
        return fail(AuthoredFrameStatus::InvalidSprite);
    }
    // The destination rectangle must lie within a generous multiple of the
    // viewport, and the viewport itself must be trusted before it is used to
    // derive that bound: begin() computed viewportValid_, and a zero,
    // negative, NaN or infinite viewport would otherwise make the bound
    // either reject everything or, for NaN/infinity, silently admit
    // everything (every comparison against NaN is false), which is exactly
    // the bypass this check exists to close.
    if (!viewportValid_) {
        return fail(AuthoredFrameStatus::InvalidViewport);
    }
    // A value out here cannot be a real screen coordinate, and left unchecked
    // it can overflow to infinity once the raster stage adds width/height to
    // x/y.
    const float boundX = kSpriteDestinationBoundsMultiple * viewportWidth_;
    const float boundY = kSpriteDestinationBoundsMultiple * viewportHeight_;
    if (sprite.hasResolvedCorners) {
        for (unsigned corner = 0; corner < 4; ++corner) {
            if (!finite(sprite.cornerX[corner]) || !finite(sprite.cornerY[corner]) ||
                sprite.cornerX[corner] < -boundX || sprite.cornerX[corner] > boundX ||
                sprite.cornerY[corner] < -boundY || sprite.cornerY[corner] > boundY) {
                return fail(AuthoredFrameStatus::InvalidSprite);
            }
        }
    } else {
        const float destinationRight = sprite.destinationX + sprite.destinationWidth;
        const float destinationBottom = sprite.destinationY + sprite.destinationHeight;
        if (sprite.destinationX < -boundX || sprite.destinationX > boundX ||
            sprite.destinationY < -boundY || sprite.destinationY > boundY ||
            destinationRight < -boundX || destinationRight > boundX ||
            destinationBottom < -boundY || destinationBottom > boundY) {
            return fail(AuthoredFrameStatus::InvalidSprite);
        }
    }
    const std::uint8_t index = static_cast<std::uint8_t>(overlay_->sprites.spriteCount);
    overlay_->sprites.sprites[overlay_->sprites.spriteCount] = sprite;
    ++overlay_->sprites.spriteCount;
    overlay_->order[overlay_->orderCount++] = {AuthoredOverlayKind::Sprite, index};
    summary_.spriteCount = overlay_->sprites.spriteCount;
    return AuthoredFrameStatus::Ok;
}

AuthoredFrameStatus AuthoredFrameAssembler::addRoundedRect(
    const AuthoredRoundedRectState& rect) noexcept {
    const auto fail = [this](AuthoredFrameStatus status) noexcept {
        if (firstFailure_ == AuthoredFrameStatus::Ok) firstFailure_ = status;
        return status;
    };
    if (!began_) return fail(AuthoredFrameStatus::NotStarted);
    if (overlay_->orderCount >= kMaxOverlaySubmissions)
        return fail(AuthoredFrameStatus::TooManyOverlaySubmissions);
    if (overlay_->roundedRectCount >= kMaxRoundedRects) {
        summary_.roundedRectCount = kMaxRoundedRects + 1;
        return fail(AuthoredFrameStatus::TooManyRoundedRects);
    }
    if (!finite(rect.destinationX) || !finite(rect.destinationY) ||
        !finite(rect.destinationWidth) || !finite(rect.destinationHeight) ||
        !finite(rect.radius) || !finite(rect.borderThickness) ||
        !finiteColor(rect.fillColor) || !finiteColor(rect.borderColor) ||
        rect.destinationWidth <= 0.0f || rect.destinationHeight <= 0.0f ||
        rect.radius < 0.0f || rect.borderThickness < 0.0f ||
        (rect.roundedCorners & ~kRoundedRectAllCorners) != 0) {
        return fail(AuthoredFrameStatus::InvalidRoundedRect);
    }
    if (!viewportValid_) return fail(AuthoredFrameStatus::InvalidViewport);
    const float boundX = kSpriteDestinationBoundsMultiple * viewportWidth_;
    const float boundY = kSpriteDestinationBoundsMultiple * viewportHeight_;
    const float right = rect.destinationX + rect.destinationWidth;
    const float bottom = rect.destinationY + rect.destinationHeight;
    if (!finite(right) || !finite(bottom) || rect.destinationX < -boundX ||
        rect.destinationX > boundX || rect.destinationY < -boundY ||
        rect.destinationY > boundY || right < -boundX || right > boundX ||
        bottom < -boundY || bottom > boundY) {
        return fail(AuthoredFrameStatus::InvalidRoundedRect);
    }
    const std::uint8_t index = static_cast<std::uint8_t>(overlay_->roundedRectCount);
    overlay_->roundedRects[overlay_->roundedRectCount++] = rect;
    overlay_->order[overlay_->orderCount++] = {AuthoredOverlayKind::RoundedRect, index};
    summary_.roundedRectCount = overlay_->roundedRectCount;
    return AuthoredFrameStatus::Ok;
}

AuthoredFrameStatus AuthoredFrameAssembler::addGlyph(const AuthoredGlyphState& glyph) noexcept {
    const auto fail = [this](AuthoredFrameStatus status) noexcept {
        if (firstFailure_ == AuthoredFrameStatus::Ok) firstFailure_ = status;
        return status;
    };
    if (!began_) return fail(AuthoredFrameStatus::NotStarted);
    if (overlay_->orderCount >= kMaxOverlaySubmissions)
        return fail(AuthoredFrameStatus::TooManyOverlaySubmissions);
    if (overlay_->glyphCount >= kMaxGlyphs) {
        summary_.glyphCount = kMaxGlyphs + 1;
        return fail(AuthoredFrameStatus::TooManyGlyphs);
    }
    if (!finite(glyph.destinationX) || !finite(glyph.destinationY) ||
        !finite(glyph.destinationWidth) || !finite(glyph.destinationHeight) ||
        !finite(glyph.sourceU0) || !finite(glyph.sourceV0) ||
        !finite(glyph.sourceU1) || !finite(glyph.sourceV1) ||
        !finiteColor(glyph.tint) || glyph.destinationWidth <= 0.0f ||
        glyph.destinationHeight <= 0.0f || glyph.texture == nullptr ||
        glyph.sourceU0 < 0.0f || glyph.sourceU0 > 1.0f ||
        glyph.sourceV0 < 0.0f || glyph.sourceV0 > 1.0f ||
        glyph.sourceU1 < 0.0f || glyph.sourceU1 > 1.0f ||
        glyph.sourceV1 < 0.0f || glyph.sourceV1 > 1.0f ||
        glyph.sourceU1 <= glyph.sourceU0 || glyph.sourceV1 <= glyph.sourceV0) {
        return fail(AuthoredFrameStatus::InvalidGlyph);
    }
    if (!viewportValid_) return fail(AuthoredFrameStatus::InvalidViewport);
    const float boundX = kSpriteDestinationBoundsMultiple * viewportWidth_;
    const float boundY = kSpriteDestinationBoundsMultiple * viewportHeight_;
    const float right = glyph.destinationX + glyph.destinationWidth;
    const float bottom = glyph.destinationY + glyph.destinationHeight;
    if (!finite(right) || !finite(bottom) || glyph.destinationX < -boundX ||
        glyph.destinationX > boundX || glyph.destinationY < -boundY ||
        glyph.destinationY > boundY || right < -boundX || right > boundX ||
        bottom < -boundY || bottom > boundY) {
        return fail(AuthoredFrameStatus::InvalidGlyph);
    }
    const std::uint16_t index = overlay_->glyphCount;
    overlay_->glyphs[overlay_->glyphCount++] = glyph;
    overlay_->order[overlay_->orderCount++] = {AuthoredOverlayKind::Glyph, index};
    summary_.glyphCount = overlay_->glyphCount;
    return AuthoredFrameStatus::Ok;
}

void AuthoredFrameAssembler::latchFailure(AuthoredFrameStatus status) noexcept {
    if (status != AuthoredFrameStatus::Ok && firstFailure_ == AuthoredFrameStatus::Ok)
        firstFailure_ = status;
}

AuthoredFrameStatus AuthoredFrameAssembler::present(IAuthoredFrameSink& sink) noexcept {
    if (!began_) {
        return AuthoredFrameStatus::NotStarted;
    }
    began_ = false;
    if (firstFailure_ != AuthoredFrameStatus::Ok) {
        return firstFailure_;
    }
    if (summary_.cameraCount == 0 || !cameraValid_) {
        return AuthoredFrameStatus::NoCamera;
    }
    if (summary_.drawableCount == 0 && overlay_->orderCount > 0) {
        if (!viewportValid_) return AuthoredFrameStatus::InvalidViewport;
        return sink.present(*frame_, *overlay_, camera_.clearColor)
                   ? AuthoredFrameStatus::Ok : AuthoredFrameStatus::PresentFailed;
    }
    if (summary_.drawableCount == 0 || !drawableValid_) {
        return AuthoredFrameStatus::NoDrawable;
    }
    if (!camera_.clearDepthEnabled) return AuthoredFrameStatus::InvalidClear;
    // Guard the geometry projection below the same way addSprite() guards
    // its destination bound: viewportWidth_/viewportHeight_ feed the focal
    // length and clip math in GeometryConfig/processGeometry, and nothing
    // upstream of this point validates them. This was already true before
    // sprites existed; it stays reachable here so a bad viewport can never
    // silently drive the projection with a zero, negative, NaN or infinite
    // value.
    if (!viewportValid_) {
        return AuthoredFrameStatus::InvalidViewport;
    }

    for (unsigned ordinal = 0; ordinal < summary_.drawableCount; ++ordinal) {
        const AuthoredDrawState& drawable = drawables_[ordinal];
        for (std::uint16_t index = 0; index < drawable.mesh.vertexCount; ++index) {
            coloredVertices_[index] = drawable.mesh.vertices[index];
            const auto& tint = drawable.materialColor;
            auto& color = coloredVertices_[index].color;
            color = drawable.modulateVertexColor
                ? ColorRgba{color.r*tint.r, color.g*tint.g, color.b*tint.b, color.a*tint.a}
                : tint;
        }
        MeshView mesh = drawable.mesh;
        mesh.vertices = coloredVertices_.get();
        const auto firstTriangle = frame_->triangleCount;
        Matrix4x4 cameraFromModel{};
        if (!makeCameraFromModel(drawable.worldFromModel, camera_.worldFromCamera, cameraFromModel)) {
            resetGeometryFrame(*frame_);
            return AuthoredFrameStatus::InvalidModelTransform;
        }
        if (drawable.lit) {
            Matrix4x4 normalMatrix{};
            if (!makeNormalMatrix(drawable.worldFromModel, normalMatrix)) {
                resetGeometryFrame(*frame_);
                return AuthoredFrameStatus::InvalidModelTransform;
            }
            for (std::uint16_t index = 0; index < drawable.mesh.vertexCount; ++index) {
                const Vec3 worldNormal = transformDirection(normalMatrix, coloredVertices_[index].normal);
                const float lengthSquared = worldNormal.x * worldNormal.x +
                                            worldNormal.y * worldNormal.y +
                                            worldNormal.z * worldNormal.z;
                float diffuseRed = lights_.ambient.r;
                float diffuseGreen = lights_.ambient.g;
                float diffuseBlue = lights_.ambient.b;
                if (lengthSquared > 1.0e-12f) {
                    const float inverseLength = 1.0f / std::sqrt(lengthSquared);
                    const Vec3 unitNormal{worldNormal.x * inverseLength,
                                          worldNormal.y * inverseLength,
                                          worldNormal.z * inverseLength};
                    for (std::uint8_t light = 0; light < lights_.directionalCount; ++light) {
                        const AuthoredDirectionalLight& source = lights_.directional[light];
                        const float lambert = -(unitNormal.x * source.direction.x +
                                                unitNormal.y * source.direction.y +
                                                unitNormal.z * source.direction.z);
                        if (lambert <= 0.0f) {
                            continue;
                        }
                        diffuseRed += source.color.r * lambert;
                        diffuseGreen += source.color.g * lambert;
                        diffuseBlue += source.color.b * lambert;
                    }
                }
                ColorRgba& color = coloredVertices_[index].color;
                color = ColorRgba{clampUnit(color.r * diffuseRed),
                                  clampUnit(color.g * diffuseGreen),
                                  clampUnit(color.b * diffuseBlue),
                                  1.0f};
            }
        }
        const GeometryConfig config{
            viewportWidth_,
            viewportHeight_,
            camera_.verticalFovRadians,
            camera_.nearPlane,
            camera_.farPlane,
        };
        const GeometryStatus status = appendGeometry(mesh, cameraFromModel, config, *frame_);
        if (status != GeometryStatus::Ok) {
            resetGeometryFrame(*frame_);
            return status == GeometryStatus::InvalidMesh ? AuthoredFrameStatus::InvalidMesh
                                                         : AuthoredFrameStatus::GeometryFailed;
        }
        frame_->batches[frame_->batchCount++] = GeometryBatch{
            firstTriangle, static_cast<std::uint16_t>(frame_->triangleCount - firstTriangle), drawable.texture};
    }
    summary_.triangleCount = frame_->triangleCount;
    summary_.clippedTriangleCount = frame_->clippedTriangleCount;
    summary_.rejectedTriangleCount = frame_->rejectedTriangleCount;
    if (!sink.present(*frame_, *overlay_, camera_.clearColor)) {
        return AuthoredFrameStatus::PresentFailed;
    }
    return AuthoredFrameStatus::Ok;
}

const AuthoredFrameSummary& AuthoredFrameAssembler::summary() const noexcept {
    return summary_;
}

const GeometryFrame& AuthoredFrameAssembler::geometry() const noexcept {
    return *frame_;
}

const SpriteFrame& AuthoredFrameAssembler::sprites() const noexcept {
    return overlay_->sprites;
}

const AuthoredOverlayFrame& AuthoredFrameAssembler::overlay() const noexcept {
    return *overlay_;
}

} // namespace helengine::dreamcast
