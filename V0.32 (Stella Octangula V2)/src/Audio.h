#pragma once

#include <cstddef>
#include <cstdint>
#include <atomic>
#include <memory>
#include <string>
#include <vector>

namespace blue::audio {
inline bool permitSilent=false, silentOutput=false;

// A second of interleaved stereo PCM. Only the decoder writes samples,
// only the SDL callback consumes them, and neither waits on the other.
struct Feed {
    std::vector<float> data=std::vector<float>(96000);
    std::atomic<std::uint64_t> written{0},consumed{0};
    std::atomic<float> gain{1};
    std::atomic<bool> paused{true};
};
void connect(Feed* stream);
void disconnect(Feed* stream);

// Native-rate PCM is shared by all active plays of the same sound.
struct Clip {
    unsigned rate, channels;
    std::vector<float> samples;
    std::size_t frames() const { return samples.size() / channels; }
};
using Samples = std::shared_ptr<const Clip>;
struct Sound {
    Samples clip;
    double duration() const;
    void unload();
};
constexpr unsigned maxVoices = 64;
struct Playback {
    std::uint64_t id;
    unsigned slot;
};

// Each channel receives a direct stereo component and a panned mono component.
// The default is an unmodified stereo signal, including for existing callers.
struct Balance {
    float direct=1, left=0, right=0;
    bool silent() const { return direct==0 && left==0 && right==0; }
};
struct BalanceUpdate {
    Playback play;
    Balance target;
};
// Invalidates stale IDs in-place to retire finished emitters on the game thread.
void applyBalances(BalanceUpdate* changes, std::size_t count);

// A sound addresses every play of that asset. A playback addresses just one.
struct Target {
    const Clip* clip = nullptr;
    std::uint64_t id = 0;
    Target(const Sound& s) : clip(s.clip.get()) {}
    Target(const Playback& p) : id(p.id) {}
};

Sound loadSound(const std::string& path);
Playback playSound(const Sound& sound, double volume, bool loop, Balance initial = {});
void pauseSound(Target target);
void resumeSound(Target target);
void stopSound(Target target);
void setSoundVolume(Target target, double volume);
void setSoundPitch(Playback play, double pitch);
void setSoundDistortion(Playback play, double amount);
bool isSoundPlaying(Target target);
bool isSoundPaused(Target target);
void setMasterVolume(double volume);
double getMasterVolume();
void stopAllSounds();
void collectFinished();
void shutdown();

} // namespace blue::audio
