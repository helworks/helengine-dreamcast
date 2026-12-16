#pragma once

#include <cstddef>
#include <cstdint>
#include <dc/sound/sound.h>
#include <dc/sound/sfxmgr.h>

namespace helengine::dreamcast {

/// Owns a fixed-size bank of short mono PCM16 cues on the AICA.
template <unsigned Count>
class DreamcastSoundEffects {
public:
    DreamcastSoundEffects() = default;
    DreamcastSoundEffects(const DreamcastSoundEffects&) = delete;
    DreamcastSoundEffects& operator=(const DreamcastSoundEffects&) = delete;
    ~DreamcastSoundEffects() { unload(); }

    bool load(const std::int16_t* pcm, std::size_t samplesPerCue, unsigned rate) noexcept {
        if (loaded_ || !pcm || !rate || !samplesPerCue || samplesPerCue > 65534 ||
            samplesPerCue % 16 || snd_init() < 0) return false;
        for (; loaded_ < Count; ++loaded_) {
            auto* data = const_cast<std::int16_t*>(pcm + samplesPerCue * loaded_);
            handles_[loaded_] = snd_sfx_load_raw_buf(reinterpret_cast<char*>(data),
                                                     samplesPerCue * 2, rate, 16, 1);
            if (handles_[loaded_] == SFXHND_INVALID) {
                unload();
                return false;
            }
        }
        return true;
    }

    bool play(unsigned index, std::uint8_t volume, std::uint8_t pan = 128) const noexcept {
        return index < loaded_ && snd_sfx_play(handles_[index], volume, pan) >= 0;
    }

    void unload() noexcept {
        while (loaded_) snd_sfx_unload(handles_[--loaded_]);
    }

private:
    sfxhnd_t handles_[Count]{};
    unsigned loaded_ = 0;
};

} // namespace helengine::dreamcast
