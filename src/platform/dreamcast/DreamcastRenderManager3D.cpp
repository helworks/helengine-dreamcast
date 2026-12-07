#include "DreamcastRenderManager3D.hpp"

#if defined(HELENGINE_DREAMCAST_HAS_GENERATED_CORE)

#include "SceneManager.hpp"
#include "AmbientLightComponent.hpp"
#include "Asset.hpp"
#include "AssetSerializer.hpp"
#include "CameraClearSettings.hpp"
#include "Core.hpp"
#include "DirectionalLightComponent.hpp"
#include "DreamcastAuthoredTransform.hpp"
#include "DreamcastRenderManager2D.hpp"
#include "DreamcastRuntimeMaterial.hpp"
#include "DreamcastRuntimeModel.hpp"
#include "Entity.hpp"
#include "ICamera.hpp"
#include "IContentStreamSource.hpp"
#include "IDrawable3D.hpp"
#include "IRenderQueue3D.hpp"
#include "IRenderVisitor3D.hpp"
#include "LightComponent.hpp"
#include "ModelAsset.hpp"
#include "ObjectManager.hpp"
#include "PlatformMaterialAsset.hpp"
#include "float4.hpp"
#include "float4x4.hpp"
#include "int2.hpp"
#include "runtime/array.hpp"
#include "runtime/native_list.hpp"
#include "system/io/stream.hpp"

#include <cmath>
#include <stdexcept>
#include <string>

namespace helengine::dreamcast {

namespace {

struct StreamLease {
    ::Stream* value;

    ~StreamLease() {
        if (value != nullptr) {
            value->Dispose();
            delete value;
        }
    }
};

void destroyAsset(::Asset* asset) noexcept {
    if (asset == nullptr) {
        return;
    }
    if (auto* disposable = dynamic_cast<::IDisposable*>(asset); disposable != nullptr) {
        disposable->Dispose();
    }
    if (asset->FormerAuthoringAssetIds != nullptr &&
        asset->FormerAuthoringAssetIds != ::Array<::HeCppString>::Empty()) {
        delete asset->FormerAuthoringAssetIds;
    }
    asset->FormerAuthoringAssetIds = nullptr;
    delete asset;
}

template <typename TAsset>
TAsset* deserializeAsset(::HeCppString path, ::IContentStreamSource* source) {
    if (source == nullptr) {
        throw std::invalid_argument("Dreamcast content stream source cannot be null.");
    }
    ::Stream* stream = source->OpenRead(path);
    if (stream == nullptr) {
        throw std::runtime_error("Dreamcast content source returned a null stream.");
    }
    StreamLease streamLease{stream};
    ::Asset* asset = ::AssetSerializer::Deserialize(stream);
    TAsset* typedAsset = dynamic_cast<TAsset*>(asset);
    if (typedAsset == nullptr) {
        destroyAsset(asset);
        throw std::invalid_argument("Cooked asset has an unexpected generated type.");
    }
    return typedAsset;
}

[[noreturn]] void rejectFrame(AuthoredFrameStatus status) {
    throw std::runtime_error(std::string("Dreamcast authored frame rejected: ") +
                             authoredFrameStatusName(status));
}

/// Visits the camera's ordered queue and forwards every enabled, layer-visible
/// drawable to the assembler. The first assembler failure is retained and
/// raised after the generated visit completes.
class DrawableCollector final : public ::IRenderVisitor3D {
public:
    DrawableCollector(AuthoredFrameAssembler& assembler, std::uint16_t cameraLayerMask) noexcept
        : assembler_(assembler), cameraLayerMask_(cameraLayerMask) {
    }

    void Visit(::IDrawable3D* drawable) override {
        if (drawable == nullptr) {
            record(AuthoredFrameStatus::InvalidMesh);
            return;
        }
        ::Entity* owner = drawable->get_Parent();
        if (owner == nullptr || !owner->get_IsHierarchyEnabled() ||
            (owner->get_LayerMask() & cameraLayerMask_) == 0) {
            return;
        }
        AuthoredDrawState state{};
        state.worldFromModel = matrixFromGenerated(owner->get_WorldTransformMatrix());
        auto* model = dynamic_cast<DreamcastRuntimeModel*>(drawable->get_Model());
        state.mesh = model != nullptr ? model->meshView() : MeshView{nullptr, 0, nullptr, 0, false};
        ::Array<::RuntimeMaterial*>* materials = drawable->get_Materials();
        auto* material = materials != nullptr && materials->get_Length() > 0
                             ? dynamic_cast<DreamcastRuntimeMaterial*>((*materials)[0])
                             : nullptr;
        state.hasMaterial = material != nullptr;
        if (material != nullptr) {
            state.materialColor = material->color();
            state.lit = material->lit();
            state.texture = material->texture();
        }
        record(assembler_.addDrawable(state));
    }

    AuthoredFrameStatus status() const noexcept {
        return status_;
    }

private:
    void record(AuthoredFrameStatus status) noexcept {
        if (status_ == AuthoredFrameStatus::Ok) {
            status_ = status;
        }
    }

    AuthoredFrameAssembler& assembler_;
    std::uint16_t cameraLayerMask_;
    AuthoredFrameStatus status_ = AuthoredFrameStatus::Ok;
};

/// Reads the enabled scene lights into the generated-header-free light state.
/// Ambient contributions sum; directional lights keep authored order and are
/// capped by the assembler, which fails rather than dropping a fifth light.
AuthoredLightState gatherLights(::ObjectManager& objectManager) {
    AuthoredLightState lights{};
    lights.ambient = ColorRgba{0.0f, 0.0f, 0.0f, 1.0f};
    ::List<::AmbientLightComponent*>* ambientLights = objectManager.get_AmbientLights();
    if (ambientLights != nullptr) {
        for (int32_t index = 0; index < ambientLights->get_Count(); ++index) {
            ::AmbientLightComponent* light = ambientLights->get_Item(index);
            if (light == nullptr) {
                continue;
            }
            ::Entity* owner = light->get_Parent();
            if (owner == nullptr || !owner->get_IsHierarchyEnabled()) {
                continue;
            }
            const ::float4 color = light->get_Color();
            const float intensity = light->get_Intensity();
            lights.ambient.r += static_cast<float>(color.X * intensity);
            lights.ambient.g += static_cast<float>(color.Y * intensity);
            lights.ambient.b += static_cast<float>(color.Z * intensity);
        }
    }

    ::List<::DirectionalLightComponent*>* directionalLights = objectManager.get_DirectionalLights();
    if (directionalLights != nullptr) {
        for (int32_t index = 0; index < directionalLights->get_Count(); ++index) {
            ::DirectionalLightComponent* light = directionalLights->get_Item(index);
            if (light == nullptr) {
                continue;
            }
            ::Entity* owner = light->get_Parent();
            if (owner == nullptr || !owner->get_IsHierarchyEnabled()) {
                continue;
            }
            if (lights.directionalCount >= kMaxDirectionalLights) {
                // Report the real count so the assembler fails explicitly.
                lights.directionalCount = static_cast<std::uint8_t>(kMaxDirectionalLights + 1);
                return lights;
            }
            const ::float4 orientation = owner->get_Orientation();
            const Vec3 forward = directionalLightForward(
                GeneratedQuaternion{static_cast<float>(orientation.X), static_cast<float>(orientation.Y), static_cast<float>(orientation.Z), static_cast<float>(orientation.W)});
            const float lengthSquared =
                forward.x * forward.x + forward.y * forward.y + forward.z * forward.z;
            if (!(lengthSquared > 1.0e-12f)) {
                continue;
            }
            const float inverseLength = 1.0f / std::sqrt(lengthSquared);
            const ::float4 color = light->get_Color();
            const float intensity = light->get_Intensity();
            lights.directional[lights.directionalCount] = AuthoredDirectionalLight{
                Vec3{forward.x * inverseLength, forward.y * inverseLength, forward.z * inverseLength},
                ColorRgba{static_cast<float>(color.X * intensity), static_cast<float>(color.Y * intensity), static_cast<float>(color.Z * intensity), 1.0f}};
            ++lights.directionalCount;
        }
    }
    return lights;
}

AuthoredCameraState gatherCamera(::ICamera& camera) {
    ::Entity* owner = camera.get_Parent();
    if (owner == nullptr) {
        rejectFrame(AuthoredFrameStatus::InvalidCamera);
    }
    AuthoredCameraState state{};
    state.worldFromCamera = matrixFromGenerated(owner->get_WorldTransformMatrix());
    state.nearPlane = static_cast<float>(camera.get_NearPlaneDistance());
    state.farPlane = static_cast<float>(camera.get_FarPlaneDistance());
    // The vertical field of view belongs to the authored camera, so one scene
    // frames the same way here as it does on every other platform.
    state.verticalFovRadians = static_cast<float>(camera.get_FieldOfView());
    const ::float4 viewport = camera.get_Viewport();
    state.viewport = AuthoredViewport{static_cast<float>(viewport.X), static_cast<float>(viewport.Y), static_cast<float>(viewport.Z), static_cast<float>(viewport.W)};
    state.hasRenderTarget = camera.get_RenderTarget() != nullptr;
    ::CameraClearSettings clear = camera.get_ClearSettings();
    state.clearColorEnabled = clear.get_ClearColorEnabled();
    state.clearDepthEnabled = clear.get_ClearDepthEnabled();
    state.clearStencilEnabled = clear.get_ClearStencilEnabled();
    const ::float4 clearColor = clear.get_ClearColor();
    state.clearColor = ColorRgba{static_cast<float>(clearColor.X), static_cast<float>(clearColor.Y), static_cast<float>(clearColor.Z), static_cast<float>(clearColor.W)};
    return state;
}

} // namespace

DreamcastRenderManager3D::DreamcastRenderManager3D() : ::RenderManager3D() {
}

void DreamcastRenderManager3D::installFrameSink(IAuthoredFrameSink* sink) noexcept {
    sink_ = sink;
}

void DreamcastRenderManager3D::installAssembler(AuthoredFrameAssembler* assembler) noexcept {
    assembler_ = assembler;
}

void DreamcastRenderManager3D::Draw() {
    ::Core* core = get_OwnerCore();
    ::ObjectManager* objectManager = core != nullptr ? core->get_ObjectManager() : nullptr;
    ::List<::ICamera*>* cameras = objectManager != nullptr ? objectManager->get_Cameras() : nullptr;
    const int32_t cameraCount = cameras != nullptr ? cameras->get_Count() : 0;
    if (sink_ == nullptr) {
        if (cameraCount == 0) {
            // RuntimeInitProbe: an empty scene performs zero work.
            lastSummary_ = AuthoredFrameSummary{};
            return;
        }
        throw std::runtime_error("Dreamcast authored draw requested before a frame sink was installed.");
    }
    if (assembler_ == nullptr) {
        // The assembler belongs to the runtime host and is shared with the 2D
        // manager. Without it there is no frame to gather into, so fail here
        // rather than dereference. Unreachable for the empty-scene probe,
        // which returned above.
        throw std::runtime_error(
            "Dreamcast authored draw requested before a frame assembler was installed.");
    }
    AuthoredFrameAssembler& assembler = *assembler_;

    const ::int2 windowSize = get_MainWindowSize();
    assembler.begin(static_cast<float>(windowSize.X), static_cast<float>(windowSize.Y));
    auto* render2D = dynamic_cast<DreamcastRenderManager2D*>(core->get_RenderManager2D());
    if (render2D == nullptr || !render2D->sharesAssembler(assembler_)) {
        throw std::runtime_error("Dreamcast final overlay requires the shared 2D frame assembler.");
    }
    // An active transition can contain a camera before its drawables finish
    // loading. Present the empty platform frame until the scene is committed.
    if (core->get_SceneManager() != nullptr &&
        core->get_SceneManager()->get_IsSceneTransitionActive()) {
        render2D->DrawDebugBuildIndicator(windowSize.X, windowSize.Y);
        const auto emptyStatus=assembler.presentEmptyTransition(*sink_,lastSummary_.clearColor);
        lastSummary_=assembler.summary();
        if(emptyStatus!=AuthoredFrameStatus::Ok) rejectFrame(emptyStatus);
        ++presentedFrames_;
        return;
    }
    AuthoredFrameStatus status = assembler.setLights(gatherLights(*objectManager));
    for (int32_t index = 0; index < cameraCount && status == AuthoredFrameStatus::Ok; ++index) {
        ::ICamera* camera = cameras->get_Item(index);
        if (camera == nullptr) {
            status = AuthoredFrameStatus::InvalidCamera;
            break;
        }
        const AuthoredCameraState cameraState = gatherCamera(*camera);
        status = assembler.setCamera(cameraState);
        if (status == AuthoredFrameStatus::InvalidClear) {
            throw std::runtime_error(std::string("Dreamcast invalid camera clear: color=") +
                (cameraState.clearColorEnabled ? "1" : "0") + " depth=" +
                (cameraState.clearDepthEnabled ? "1" : "0") + " stencil=" +
                (cameraState.clearStencilEnabled ? "1" : "0"));
        }
        if (status != AuthoredFrameStatus::Ok) {
            break;
        }
        DrawableCollector collector(assembler, camera->get_LayerMask());
        ::IRenderQueue3D* queue = camera->get_RenderQueue3D();
        if (queue == nullptr) {
            status = AuthoredFrameStatus::NoDrawable;
            break;
        }
        queue->VisitOrdered(&collector);
        status = collector.status();
    }
    // Sprites are gathered after the geometry and before present(), so both
    // lists reach the sink as one frame. Nothing in the generated Core drives
    // the 2D pass on this platform - Core::Draw calls only
    // RenderManager3D::Draw - so it is driven from here, at the one point in
    // the frame where it can still join this assembly.
    //
    // The 2D manager is fetched from the Core rather than assumed, and is
    // required to be gathering into *this* frame's assembler: the Core is
    // what actually dispatches a drawable's Draw() to a 2D manager, so a
    // frame assembled against any other manager would drop every sprite and
    // still report success.
    if (status == AuthoredFrameStatus::Ok && cameraCount > 0) {
        render2D->Draw();
    }
    if (status == AuthoredFrameStatus::Ok) {
        render2D->DrawDebugBuildIndicator(windowSize.X, windowSize.Y);
        status = cameraCount == 0 ? assembler.presentEmptyTransition(*sink_, lastSummary_.clearColor)
                                  : assembler.present(*sink_);
    }
    lastSummary_ = assembler.summary();
    if (status != AuthoredFrameStatus::Ok) {
        rejectFrame(status);
    }
    ++presentedFrames_;
}

void DreamcastRenderManager3D::Dispose() {
    sink_ = nullptr;
    // Borrowed, never owned: the host outlives this manager and frees it.
    assembler_ = nullptr;
    ::RenderManager3D::Dispose();
}

const AuthoredFrameSummary& DreamcastRenderManager3D::lastFrameSummary() const noexcept {
    return lastSummary_;
}

std::uint32_t DreamcastRenderManager3D::presentedFrameCount() const noexcept {
    return presentedFrames_;
}

::RuntimeMaterial* DreamcastRenderManager3D::BuildMaterialFromCooked(
    ::PlatformMaterialAsset* materialAsset) {
    if (materialAsset == nullptr) {
        throw std::invalid_argument("Dreamcast material asset cannot be null.");
    }
    return DreamcastRuntimeMaterial::Create(*materialAsset);
}

::RuntimeMaterial* DreamcastRenderManager3D::BuildMaterialFromCooked(
    ::HeCppString cookedAssetPath,
    ::IContentStreamSource* contentStreamSource) {
    if (cookedAssetPath.empty()) {
        throw std::invalid_argument("Dreamcast cooked material path cannot be empty.");
    }
    ::PlatformMaterialAsset* asset =
        deserializeAsset<::PlatformMaterialAsset>(cookedAssetPath, contentStreamSource);
    try {
        ::RuntimeMaterial* runtime = DreamcastRuntimeMaterial::Create(*asset, contentStreamSource);
        destroyAsset(asset);
        return runtime;
    } catch (...) {
        destroyAsset(asset);
        throw;
    }
}

::RuntimeModel* DreamcastRenderManager3D::BuildModelFromCooked(
    ::HeCppString cookedAssetPath,
    ::IContentStreamSource* contentStreamSource) {
    if (cookedAssetPath.empty()) {
        throw std::invalid_argument("Dreamcast cooked model path cannot be empty.");
    }
    ::ModelAsset* asset = deserializeAsset<::ModelAsset>(cookedAssetPath, contentStreamSource);
    return DreamcastRuntimeModel::CreateOwned(asset);
}

::RuntimeModel* DreamcastRenderManager3D::BuildModelFromRaw(::ModelAsset* data) {
    (void)data;
    throw std::runtime_error("Dreamcast raw model creation is unsupported; use cooked assets.");
}

void DreamcastRenderManager3D::ReleaseMaterial(::RuntimeMaterial* material) {
    if (material == nullptr) {
        throw std::invalid_argument("Dreamcast material cannot be null.");
    }
    material->Dispose();
    delete material;
}

void DreamcastRenderManager3D::ReleaseModel(::RuntimeModel* model) {
    if (model == nullptr) {
        throw std::invalid_argument("Dreamcast model cannot be null.");
    }
    model->Dispose();
    delete model;
}

} // namespace helengine::dreamcast

#endif
