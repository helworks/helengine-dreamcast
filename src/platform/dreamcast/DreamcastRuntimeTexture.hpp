#pragma once

#include "DreamcastRasterRenderer.hpp"
#if defined(HELENGINE_DREAMCAST_HAS_GENERATED_CORE)
#include "RuntimeTexture.hpp"
#endif

#include <cstddef>
#include <cstdint>
#include <string>

namespace helengine::dreamcast {

/// Shared DCTX upload and fenced retirement for native and generated hosts.
class DreamcastTexture {
public:
    DreamcastTexture() = default;
    ~DreamcastTexture();
    DreamcastTexture(const DreamcastTexture&) = delete;
    DreamcastTexture& operator=(const DreamcastTexture&) = delete;
    void load(const std::string& path, const std::uint8_t* bytes, std::size_t length);
    void releaseVideoMemory() noexcept;
    const SpriteTexture& spriteTexture() const noexcept;

private:
    SpriteTexture texture_{};
    int paletteFirst_ = -1;
    unsigned paletteEntries_ = 0;
};

#if defined(HELENGINE_DREAMCAST_HAS_GENERATED_CORE)
/// The generated Width and Height describe the used rectangle of the PVR texture.
class DreamcastRuntimeTexture final : public ::RuntimeTexture {
public:
    /// Parses a legacy or native DCTX buffer, allocates video and palette memory,
    /// and uploads its already prepared pixel/layout payload.
    ///
    /// The payload is already twiddled by the builder, so it is uploaded with
    /// pvr_txr_load, a plain byte copy. pvr_txr_load_ex is deliberately not
    /// used: its documentation states that it always twiddles regardless of
    /// flags, which would twiddle already-twiddled data.
    ///
    /// @param cookedAssetPath path the bytes were read from, used in failure messages.
    /// @param bytes           whole cooked file, header followed by pixels.
    /// @param length          number of bytes available at `bytes`.
    /// @return an owned texture; the caller takes ownership.
    /// @throws std::runtime_error if the buffer does not parse, if the padded
    ///         side is outside the range the PVR can sample, or if the video
    ///         memory allocation fails.
    static DreamcastRuntimeTexture* CreateFromCooked(const std::string& cookedAssetPath,
                                                     const std::uint8_t* bytes,
                                                     std::size_t length);

    ~DreamcastRuntimeTexture() override;

    DreamcastRuntimeTexture(const DreamcastRuntimeTexture&) = delete;
    DreamcastRuntimeTexture& operator=(const DreamcastRuntimeTexture&) = delete;

    /// Frees the video memory allocation and marks the texture disposed.
    /// Idempotent: a second call is a no-op.
    void Dispose() override;

    /// The raster stage's view of this texture. Remains valid until Dispose.
    const SpriteTexture& spriteTexture() const noexcept;

private:
    DreamcastRuntimeTexture();

    DreamcastTexture native_;
};
#endif

} // namespace helengine::dreamcast
