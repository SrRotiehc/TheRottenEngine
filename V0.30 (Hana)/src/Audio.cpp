#include "Audio.h"
#include <SDL2/SDL.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <stdexcept>

namespace blue::audio {
namespace {
constexpr unsigned outputRate = 48000;
struct Voice {
    Samples clip;
    std::uint64_t id = 0;
    std::uint64_t cursor = 0; // input frames in units of 1 / outputRate
    float gain = 1;
    bool loop = false, paused = false;
    Balance current{}, target{};

    bool matches(Target t) const {
        return id && (id == t.id || clip.get() == t.clip);
    }
};

std::array<Voice, maxVoices> voices;
std::array<Feed*,16> feeds{};
std::atomic<bool> pending{false};
SDL_AudioDeviceID device = 0;
std::uint64_t serial = 0;
double master = 1;

// Game-side calls run under the GIL. Only the device callback runs concurrently.
struct Lock {
    Lock() { if (device) SDL_LockAudioDevice(device); }
    ~Lock() { if (device) SDL_UnlockAudioDevice(device); }
};

double checked(double volume) {
    if (!(volume >= 0 && volume <= 1))
        throw std::invalid_argument("Volume must be between 0.0 and 1.0");
    return volume;
}

// The callback only reads PCM, advances cursors and mixes. It never calls Python,
// acquires a lock, reads files, allocates memory or frees finished buffers.
void SDLCALL mix(void*, Uint8* stream, int bytes) noexcept {
    auto* out = reinterpret_cast<float*>(stream);
    const auto count = bytes / sizeof(float);
    std::fill_n(out, count, 0.0f);
    for (auto* stream:feeds) {
        if (!stream || stream->paused.load(std::memory_order_relaxed)) continue;
        auto cursor=stream->consumed.load(std::memory_order_relaxed);
        auto available=stream->written.load(std::memory_order_acquire)-cursor;
        auto n=std::min<std::size_t>(available,count);
        float gain=float(master)*stream->gain.load(std::memory_order_relaxed);
        auto index=cursor%stream->data.size();
        for (std::size_t i=0;i<n;++i) {
            out[i]+=gain*stream->data[index];
            if (++index==stream->data.size()) index=0;
        }
        stream->consumed.store(cursor+n,std::memory_order_release);
    }
    for (auto& v : voices) {
        if (!v.id || v.paused) continue;
        const Clip& c = *v.clip;
        const auto frames = c.frames();
        const auto end = std::uint64_t(frames) * outputRate;
        const float gain = static_cast<float>(master * v.gain);
        const Balance from=v.current, to=v.target;
        v.current=to;
        if (gain==0 || (from.silent() && to.silent())) {
            // A muted voice still advances and finishes on the same frame.
            v.cursor+=(count/2)*c.rate;
            if (v.cursor>=end) {
                if (v.loop) v.cursor%=end;
                else {
                    v.cursor=((end+c.rate-1)/c.rate)*c.rate;
                    v.id=0;
                    pending.store(true,std::memory_order_relaxed);
                }
            }
            continue;
        }
        // Interpolate changes over one buffer, including transitions between
        // a world source and ordinary stereo. Do not reset the playback cursor.
        const bool direct=from.direct==1 && to.direct==1;
        const bool steady=from.direct==to.direct && from.left==to.left && from.right==to.right;
        const float step=steady ? 0.f : 2.f/static_cast<float>(count);
        auto spatial=[&](float* dst, std::size_t frame, float l, float r) {
            const float mono=0.5f*(l+r);
            if (steady) {
                dst[0]+=gain*to.left*mono;
                dst[1]+=gain*to.right*mono;
                return;
            }
            const float t=static_cast<float>(frame+1)*step;
            const float stereo=from.direct+t*(to.direct-from.direct);
            dst[0]+=gain*(stereo*l+mono*(from.left+t*(to.left-from.left)));
            dst[1]+=gain*(stereo*r+mono*(from.right+t*(to.right-from.right)));
        };
        if (c.rate==outputRate) {
            // No resampling. Work on contiguous spans up to the loop boundary.
            std::size_t pos=v.cursor/outputRate;
            for (std::size_t i=0;i<count/2;) {
                auto n=std::min(frames-pos,count/2-i);
                auto* dst=out+2*i;
                const auto* src=c.samples.data()+pos*c.channels;
                if (!direct) {
                    for (std::size_t j=0;j<n;++j,src+=c.channels)
                        spatial(dst+2*j,i+j,src[0],src[c.channels-1]);
                } else if (c.channels==2) {
                    for (std::size_t j=0;j<2*n;++j) dst[j]+=gain*src[j];
                } else {
                    for (std::size_t j=0;j<n;++j) {
                        float x=gain*src[j];
                        dst[2*j]+=x;
                        dst[2*j+1]+=x;
                    }
                }
                i+=n;
                pos+=n;
                if (pos==frames) {
                    if (v.loop) pos=0;
                    else {
                        v.id=0;
                        pending.store(true,std::memory_order_relaxed);
                        break;
                    }
                }
            }
            v.cursor=std::uint64_t(pos)*outputRate;
            continue;
        }
        for (std::size_t i = 0; i + 1 < count; i += 2) {
            const auto frame = v.cursor / outputRate;
            const auto next = frame + 1 < frames ? frame + 1 : (v.loop ? 0 : frame);
            const float t = float(v.cursor % outputRate) / outputRate;
            const float* a = &c.samples[frame * c.channels];
            const float* b = &c.samples[next * c.channels];
            const auto right = c.channels - 1; // duplicate mono to both outputs
            const float l=a[0]+t*(b[0]-a[0]), r=a[right]+t*(b[right]-a[right]);
            if (direct) {
                out[i]+=gain*l;
                out[i+1]+=gain*r;
            } else spatial(out+i,i/2,l,r);
            v.cursor += c.rate;
            if (v.cursor >= end) {
                if (v.loop) v.cursor %= end;
                else {
                    v.id = 0;
                    pending.store(true, std::memory_order_relaxed);
                    break;
                }
            }
        }
    }
    for (std::size_t i = 0; i < count; ++i) out[i] = std::clamp(out[i], -1.0f, 1.0f);
}

void openDevice() {
    if (device) return;
    if (SDL_InitSubSystem(SDL_INIT_AUDIO) != 0)
        throw std::runtime_error(std::string("Audio initialization failed: ") + SDL_GetError());
    SDL_AudioSpec spec{};
    spec.freq = outputRate;
    spec.format = AUDIO_F32SYS;
    spec.channels = 2;
    spec.samples = 512;
    spec.callback = mix;
    device = SDL_OpenAudioDevice(nullptr, 0, &spec, nullptr, 0);
    if (!device) {
        std::string message = SDL_GetError();
        SDL_QuitSubSystem(SDL_INIT_AUDIO);
        throw std::runtime_error("Cannot open the audio output: " + message);
    }
    SDL_PauseAudioDevice(device, 0);
}

template<class F>
void forEach(Target target, F action) {
    Lock lock;
    for (auto& v : voices) if (v.matches(target)) action(v);
}
} // namespace

void connect(Feed* stream) {
    openDevice();
    Lock lock;
    for (auto& entry:feeds) if (!entry) { entry=stream; return; }
    throw std::runtime_error("TRE already has 16 active movie soundtracks.");
}
void disconnect(Feed* stream) {
    Lock lock;
    for (auto& entry:feeds) if (entry==stream) entry=nullptr;
}

double Sound::duration() const {
    if (!clip) throw std::runtime_error("Sound is unloaded");
    return double(clip->frames()) / clip->rate;
}

void Sound::unload() {
    if (clip) stopSound(*this);
    clip.reset();
}

void collectFinished() {
    if (!pending.load(std::memory_order_relaxed)) return;
    // Move ownership out of the critical section before releasing large buffers.
    std::array<Samples, maxVoices> retired;
    Lock lock;
    for (std::size_t i = 0; i < voices.size(); ++i)
        if (!voices[i].id) retired[i] = std::move(voices[i].clip);
    pending.store(false, std::memory_order_relaxed);
}

void applyBalances(BalanceUpdate* changes, std::size_t count) {
    Lock lock;
    for (std::size_t i=0;i<count;++i) {
        auto& change=changes[i];
        const auto slot=change.play.slot;
        if (slot>=voices.size() || !change.play.id || voices[slot].id!=change.play.id)
            change.play.id=0;
        else voices[slot].target=change.target;
    }
}

Playback playSound(const Sound& sound, double volume, bool loop, Balance initial) {
    const float gain = static_cast<float>(checked(volume));
    if (!sound.clip) throw std::runtime_error("Cannot play an unloaded sound");
    openDevice();
    Samples retired;
    Lock lock;
    for (auto& v : voices) {
        if (v.id) continue;
        retired = std::move(v.clip);
        if (++serial == 0) ++serial;
        v = {sound.clip, serial, 0, gain, loop, false, initial, initial};
        return {v.id, static_cast<unsigned>(&v-voices.data())};
    }
    throw std::runtime_error("All 64 audio channels are in use");
}

void pauseSound(Target t) { forEach(t, [](Voice& v) { v.paused = true; }); }
void resumeSound(Target t) { forEach(t, [](Voice& v) { v.paused = false; }); }
void stopSound(Target t) {
    forEach(t, [](Voice& v) { v.id = 0; pending.store(true, std::memory_order_relaxed); });
    collectFinished();
}
void setSoundVolume(Target t, double volume) {
    const float gain = static_cast<float>(checked(volume));
    forEach(t, [gain](Voice& v) { v.gain = gain; });
}
bool isSoundPlaying(Target t) {
    bool playing = false;
    forEach(t, [&](Voice& v) { playing |= !v.paused; });
    return playing;
}
bool isSoundPaused(Target t) {
    bool paused = false;
    forEach(t, [&](Voice& v) { paused |= v.paused; });
    return paused;
}
void setMasterVolume(double volume) {
    checked(volume);
    Lock lock;
    master = volume;
}
double getMasterVolume() {
    Lock lock;
    return master;
}
void stopAllSounds() {
    {
        Lock lock;
        for (auto& v : voices) v.id = 0;
        pending.store(true, std::memory_order_relaxed);
    }
    collectFinished();
}
void shutdown() {
    if (device) {
        SDL_CloseAudioDevice(device);
        device = 0;
        SDL_QuitSubSystem(SDL_INIT_AUDIO);
    }
    feeds.fill(nullptr);
    stopAllSounds();
    master = 1;
    // Keep the serial increasing so a previous session's handles stay inert.
}
} // namespace blue::audio
