#pragma once
#include <nanobind/nanobind.h>

namespace blue {
bool fallbackGpu();
void openGpuLibrary();
void closeGpuLibrary();
// Validate explicit Mesa selection after the context is created, before allocating graphics resources.
void verifyGpu(const char* renderer, const char* version);
void bindGpu(nanobind::module_& module, const bool& contextActive);
}
