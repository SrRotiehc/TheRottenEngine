// Real nanobind extension using a target CPython ABI, not a desktop module.
#include <nanobind/nanobind.h>
namespace nb=nanobind;
extern "C" int tre_android_physics_probe(double*) noexcept;
NB_MODULE(tre_android_probe, m) {
    m.def("physics_smoke", [] {
        double out[3]{};
        if(tre_android_physics_probe(out))
            throw std::runtime_error("TRE Android physics smoke failed.");
        return nb::make_tuple(out[0],out[1],out[2]);
    });
}
