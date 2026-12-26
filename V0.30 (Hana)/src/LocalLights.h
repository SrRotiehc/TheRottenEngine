#pragma once

// The registry never owns an emitter. Source geometry need not be drawn.
struct ObjectLight {
    Color color{255,255,255};
    phys::Vec offset{};
    float intensity=1, radius=10, angle=180;
    bool enabled=true;
};
struct LocalLights {
    static constexpr int capacity=16;
    using Packed=std::array<float,4>;
    std::array<Packed,capacity> positions{}, powers{}, axes{};
    int count=0;

    void collect(const Camera&);
    void send(Pipeline& p) const {
        gl.Uniform1i(p.uLightCount,count);
        if(!count)return;
        gl.Uniform4fv(p.uLightPositions,count,positions.front().data());
        gl.Uniform4fv(p.uLightPowers,count,powers.front().data());
        gl.Uniform4fv(p.uLightAxes,count,axes.front().data());
    }
};
std::vector<std::weak_ptr<Model>> lightSources;
