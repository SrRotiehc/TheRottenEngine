#pragma once
#include <nanobind/nanobind.h>

namespace blue {
bool fallbackGpu();
void bindGpu(nanobind::module_& module, const bool& contextActive);
}
