#include "DreamcastRuntimeMaterial.hpp"

#if defined(HELENGINE_DREAMCAST_HAS_GENERATED_CORE)

#include "MaterialBlendMode.hpp"
#include "DreamcastContentPath.hpp"
#include "DreamcastRuntimeTexture.hpp"
#include "IContentStreamSource.hpp"
#include "system/io/stream.hpp"
#include <array>
#include <string>
#include <vector>
#include "MaterialCullMode.hpp"
#include "MaterialRenderState.hpp"

#include <memory>
#include <stdexcept>

namespace helengine::dreamcast {
namespace {
constexpr std::size_t kMaxCookedTextureBytes = 1024u * 1024u;
struct TextureSlot {
    ::IContentStreamSource* source = nullptr;
    std::string path;
    std::weak_ptr<DreamcastRuntimeTexture> value;
};
// Bounded weak cache: materials share VRAM/palette reservations; it owns no
// resource after the last material is released. Different content sources do
// not alias even if their relative paths match.
std::array<TextureSlot, GeometryFrame::kMaxBatches> textureSlots;

std::shared_ptr<DreamcastRuntimeTexture> loadTexture(const std::string& path,
                                                    ::IContentStreamSource* source) {
    if (source == nullptr) throw std::invalid_argument("Dreamcast textured material requires its content source.");
    const auto canonical = normalizeContentPath(path);
    if (canonical.compare(0, 11, "/rd/cooked/") != 0)
        throw std::invalid_argument("Dreamcast material texture must identify a cooked content artifact.");
    TextureSlot* available = nullptr;
    for (auto& slot : textureSlots) {
        auto live = slot.value.lock();
        if (live && slot.source == source && slot.path == canonical) return live;
        if (!live && available == nullptr) available = &slot;
    }
    if (available == nullptr) throw std::runtime_error("Dreamcast material texture capacity of 32 live resources exceeded.");
    struct StreamLease {
        ::Stream* value;
        ~StreamLease() { if (value != nullptr) { value->Dispose(); delete value; } }
    } stream{source->OpenRead(path)};
    if (stream.value == nullptr) throw std::runtime_error("Dreamcast texture content source returned a null stream: " + path);
    const std::size_t length = stream.value->Length();
    if (length == 0 || length > kMaxCookedTextureBytes)
        throw std::runtime_error("Dreamcast material texture payload is outside the 1 MiB cooked limit: " + path);
    std::vector<std::uint8_t> bytes(length);
    std::size_t filled = 0;
    while (filled < length) {
        const auto count = stream.value->Read(bytes.data(), filled, length - filled);
        if (count == 0 || count > length - filled)
            throw std::runtime_error("Dreamcast material texture read was incomplete: " + path);
        filled += count;
    }
    auto texture = std::shared_ptr<DreamcastRuntimeTexture>(
        DreamcastRuntimeTexture::CreateFromCooked(path, bytes.data(), bytes.size()));
    if (!renderer_detail::validGeometryTexture(texture->spriteTexture()))
        throw std::invalid_argument("Dreamcast material requires a color texture; bump textures need a separate lighting pass.");
    available->source = source;
    available->path = canonical;
    available->value = texture;
    return texture;
}
} // namespace


DreamcastRuntimeMaterial::DreamcastRuntimeMaterial() : ::RuntimeMaterial() {
    set_LightingModel(::RuntimeMaterialLightingModel::Unlit);
    set_SupportsNormalMapping(false);
    set_SupportsEmissive(false);
    set_CastsShadows(false);
    set_ReceivesShadows(false);
}

DreamcastRuntimeMaterial* DreamcastRuntimeMaterial::Create(
    const ::PlatformMaterialAsset& asset, ::IContentStreamSource* source) {
    if (asset.RendererFamilyId != "dc-standard" ||
        asset.DoubleSided || asset.UseVertexColor || asset.BaseColorA != 255) {
        throw std::invalid_argument("Dreamcast material does not match the opaque dc-standard contract.");
    }
    auto runtime = std::unique_ptr<DreamcastRuntimeMaterial>(new DreamcastRuntimeMaterial());
    try {
        runtime->set_Id(asset.Id);
        runtime->lit_ = asset.Lit;
        if (!asset.TextureRelativePath.empty())
            runtime->texture_ = loadTexture(asset.TextureRelativePath.raw(), source);
        runtime->color_ = ColorRgba{
            static_cast<float>(asset.BaseColorR) / 255.0f,
            static_cast<float>(asset.BaseColorG) / 255.0f,
            static_cast<float>(asset.BaseColorB) / 255.0f,
            1.0f,
        };
        ::MaterialRenderState* state = runtime->get_RenderState();
        state->set_BlendMode(::MaterialBlendMode::Opaque);
        state->set_CullMode(::MaterialCullMode::Back);
        state->set_DepthTestEnabled(true);
        state->set_DepthWriteEnabled(true);
        return runtime.release();
    } catch (...) {
        throw;
    }
}

DreamcastRuntimeMaterial::~DreamcastRuntimeMaterial() {
    Dispose();
}

void DreamcastRuntimeMaterial::Dispose() {
    if (!disposed_) {
        disposed_ = true;
        texture_.reset();
        ::RuntimeMaterial::Dispose();
    }
}

ColorRgba DreamcastRuntimeMaterial::color() const noexcept {
    return color_;
}

const SpriteTexture* DreamcastRuntimeMaterial::texture() const noexcept {
    return texture_ ? &texture_->spriteTexture() : nullptr;
}

bool DreamcastRuntimeMaterial::lit() const noexcept {
    return lit_;
}

} // namespace helengine::dreamcast

#endif
