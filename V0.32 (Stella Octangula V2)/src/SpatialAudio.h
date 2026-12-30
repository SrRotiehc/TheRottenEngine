#pragma once

// Only the game thread reads transforms. The device callback receives gains,
// never a Model or Python object. Model::unload removes its bindings even
// on destruction, so looping sounds cannot keep a model alive.
namespace spatial {
namespace audio = blue::audio;
struct Source {
    Model* model=nullptr;
    phys::Vec point{};
    double inner=1, outer=50;
    bool enabled=false;

    audio::Balance balance(const phys::Vec& right) const {
        if (!enabled) return {};
        if (model) model->follow();
        const auto& pos=model ? model->data.pos : point;
        const auto& eye=g_camera.pos;
        const double x=pos[0]-eye[0], y=pos[1]-eye[1], z=pos[2]-eye[2];
        const double distance=std::hypot(x,y,z);
        if (!(distance<outer)) return {0,0,0};
        const double gain=distance<=inner ? 1.0 : (outer-distance)/(outer-inner);
        const double pan=distance==0 ? 0.0 :
            std::clamp((x*right[0]+y*right[1]+z*right[2])/distance,-1.0,1.0);
        return {0,float(gain*std::sqrt(0.5*(1-pan))),float(gain*std::sqrt(0.5*(1+pan)))};
    }
};

Source source(Model* object,py::handle value,double minDistance,double maxDistance) {
    if (!(minDistance>=0 && minDistance<maxDistance && std::isfinite(maxDistance)))
        throw py::value_error("TRE spatial sound needs finite distances with 0 <= minDistance < maxDistance.");
    Source result;
    if (!object && value.is_none()) return result;
    if (!object && py::isinstance<Model>(value)) object=py::cast<Model*>(value);
    if (object) {
        if (!object->data.mesh) throw std::runtime_error("TRE cannot attach sound to an unloaded model.");
        result.model=object;
    } else {
        result.point=finiteValues(argument<phys::Vec>(value,"sound source","a Model, three coordinates or None"),"sound source");
    }
    result.enabled=true;
    result.inner=minDistance;
    result.outer=maxDistance;
    return result;
}

struct Binding {
    audio::Playback play;
    Source source;
};
std::array<Binding,audio::maxVoices> bindings{};
std::bitset<audio::maxVoices> active;

void bind(audio::Playback play,const Source& source) {
    bindings[play.slot]={play,source};
    active.set(play.slot,source.enabled);
}

audio::Playback play(py::handle sound,py::handle volume,bool loop,const Source& emitter) {
    if (!py::isinstance<audio::Sound>(sound))
        throw py::type_error("TRE playSound() expects a Sound. Load the file with tre.loadSound(path) first.");
    const auto gain=argument<double>(volume,"playSound().volume","a number between 0 and 1");
    const auto initial=emitter.enabled ? emitter.balance(Attachment::cameraPose(g_camera).axes()[0]) : audio::Balance{};
    auto handle=audio::playSound(py::cast<const audio::Sound&>(sound),gain,loop,initial);
    bind(handle,emitter);
    return handle;
}

void setSource(audio::Playback play,py::handle value,double minDistance,double maxDistance) {
    const auto emitter=source(nullptr,value,minDistance,maxDistance);
    audio::BalanceUpdate change{play,emitter.balance(Attachment::cameraPose(g_camera).axes()[0])};
    audio::applyBalances(&change,1);
    if (!change.play.id)
        throw std::runtime_error("TRE setSoundSource() needs a playing or paused playback.");
    bind(play,emitter);
}

void release(Model* model) {
    if (active.none()) return;
    for (unsigned i=0;i<bindings.size();++i) {
        if (!active[i] || bindings[i].source.model!=model) continue;
        audio::stopSound(bindings[i].play);
        active.reset(i);
        bindings[i]={};
    }
}

void update() {
    if (active.none()) return;
    const auto right=Attachment::cameraPose(g_camera).axes()[0];
    std::array<audio::BalanceUpdate,audio::maxVoices> changes;
    std::size_t n=0;
    for (unsigned i=0;i<bindings.size();++i) {
        if (!active[i]) continue;
        const auto& b=bindings[i];
        changes[n++]={b.play,b.source.balance(right)};
    }
    // Take the device lock only once after all per-source math and link updates.
    audio::applyBalances(changes.data(),n);
    for (std::size_t j=0;j<n;++j) {
        const auto& play=changes[j].play;
        if (play.id) continue;
        active.reset(play.slot);
        bindings[play.slot]={};
    }
}
} // namespace spatial
