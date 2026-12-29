// Deterministic callback tests: no speaker, real-time sleeps, or Python.
// Include the implementation to exercise the actual private mixer.
#include "../src/Audio.cpp"
#include <cassert>
#include <iostream>

using namespace blue::audio;

static Playback startVoice(std::vector<float> data,unsigned channels=1,unsigned rate=48000,
                           bool loop=true,float gain=1,Balance balance={}) {
    static std::uint64_t token=0;
    auto& voice=voices[0];
    voice={std::make_shared<Clip>(Clip{rate,channels,std::move(data)}),++token,0,gain,loop,false,balance,balance};
    return {voice.id,0};
}
static std::vector<float> render(unsigned frames) {
    std::vector<float> result(frames*2);
    mix(nullptr,reinterpret_cast<Uint8*>(result.data()),int(result.size()*sizeof(float)));
    return result;
}
static void samples(std::vector<float> expected) {
    auto actual=render(unsigned(expected.size()));
    for (std::size_t i=0;i<expected.size();++i) {
        assert(std::abs(actual[2*i]-expected[i])<1e-6);
        assert(std::abs(actual[2*i+1]-expected[i])<1e-6);
    }
}
int main() {
    // Default unity/native-rate behavior + fractional linear interpolation.
    auto voice=startVoice({.25f,0,-.25f,0});
    samples({.25f,0,-.25f,0,.25f});
    setSoundPitch(voice,.5);
    samples({0,-.125f,-.25f,-.125f,0,.125f,.25f,.125f});
    setSoundPitch(voice,2);
    samples({0,0,0});
    setSoundPitch(voice,1);
    samples({0,.25f,0,-.25f});
    // Changing to unity on a fractional cursor must not snap to a frame.
    voice=startVoice({0,.25f,.5f,.75f});
    setSoundPitch(voice,.5);
    samples({0});
    setSoundPitch(voice,1);
    samples({.125f,.375f,.625f,.375f});
    // Default sample-rate conversion still uses exact old pitch-1 steps.
    voice=startVoice({0,.5f,0,-.5f},1,24000);
    samples({0,.25f,.5f,.25f,0,-.25f,-.5f,-.25f});
    // Muted voices progress with pitch and finish; pause freezes cursor.
    voice=startVoice({1.f,1.f,1.f,1.f,1.f},1,48000,false,0);
    setSoundPitch(voice,2);
    pauseSound(voice);
    samples({0,0,0,0});
    assert(isSoundPaused(voice) && voices[0].cursor==0);
    resumeSound(voice);
    samples({0,0});
    assert(isSoundPlaying(voice));
    samples({0});
    assert(!isSoundPlaying(voice));
    // A very short looping clip can cross multiple loop boundaries each sample.
    voice=startVoice({.25f,-.25f});
    setSoundPitch(voice,4);
    samples({.25f,.25f,.25f,.25f});
    // Per-voice stereo saturation ramps across one buffer and leaves balance,
    // original PCM, and default gain intact. Verify steady and reset values.
    voice=startVoice({.25f,-.125f},2,48000,true,.5f);
    auto clean=render(2);
    assert(clean[0]==.125f && clean[1]==-.0625f);
    setSoundDistortion(voice,1);
    auto ramp=render(8);
    assert(ramp.front()>.125f && ramp.front()<.375f);
    assert(std::abs(ramp[14]-.375f)<1e-6 && std::abs(ramp[15]+.28125f)<1e-6);
    auto steady=render(2);
    assert(steady[0]==.375f && steady[1]==-.28125f);
    setSoundDistortion(voice,0);
    ramp=render(8);
    assert(ramp[0]<.375f && ramp[0]>.125f && ramp[14]==.125f && ramp[15]==-.0625f);
    assert(render(2)==clean);
    // Distortion before spatial folding/pan and independent voice identity.
    voice=startVoice({.25f,0},2,48000,true,1.f,{0,1,0});
    setSoundDistortion(voice,1);
    render(8);
    steady=render(1);
    assert(steady[0]==.375f && steady[1]==0);
    auto stale=voice;
    voice=startVoice({.25f});
    bool rejected=false;
    try { setSoundPitch(stale,2); } catch (const std::runtime_error&) { rejected=true; }
    assert(rejected);
    rejected=false;
    try { setSoundDistortion(stale,1); } catch (const std::runtime_error&) { rejected=true; }
    assert(rejected);
    samples({.25f,.25f});
    std::cout<<"AUDIO_EFFECTS_NATIVE_OK\n";
}
