#pragma once
#include <array>

namespace blue {
// Shared shader inputs. Positions are relative to the current camera,
// directions are world-space vectors. W contains radial and cone falloff.
struct LocalLightData {
    static constexpr int capacity=32;
    using Packed=std::array<float,4>;
    std::array<Packed,capacity> positions{}, powers{}, axes{};
    int count=0;
};
}
