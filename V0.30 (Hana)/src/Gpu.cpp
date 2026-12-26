#include "Gpu.h"
#ifdef _WIN32
#include <dxgi.h>
#include <wrl/client.h>
#endif
#include <nanobind/stl/string.h>
#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

namespace blue {
namespace {
namespace py = nanobind;
namespace fs = std::filesystem;
struct Gpu {
    std::string slot, driver, name;
    bool boot;
    int rank=0;
};

#ifdef _WIN32
std::vector<Gpu> listGpus() {
    using Microsoft::WRL::ComPtr;
    ComPtr<IDXGIFactory1> factory;
    std::vector<Gpu> result;
    if (FAILED(CreateDXGIFactory1(IID_PPV_ARGS(&factory)))) return result;
    for (UINT i=0;;++i) {
        ComPtr<IDXGIAdapter1> adapter;
        if (FAILED(factory->EnumAdapters1(i,&adapter))) break;
        DXGI_ADAPTER_DESC1 d{};
        if (FAILED(adapter->GetDesc1(&d)) || (d.Flags & DXGI_ADAPTER_FLAG_SOFTWARE)) continue;
        char name[512]{};
        if (!WideCharToMultiByte(CP_UTF8,0,d.Description,-1,name,sizeof(name),nullptr,nullptr)) continue;
        result.push_back({std::to_string(i),"DXGI",name,false});
    }
    return result;
}
void selectGpu(const std::vector<Gpu>& gpus, int index, py::dict&,bool=false) {
    // SDL2/WGL has no portable adapter selector. Do not label an ignored request as selected.
    if (index>=0 && gpus.size()>1)
        throw std::runtime_error("TRE setGPU(): choose the Python executable in Windows Settings > System > Display > Graphics, restart it and check tre.gpuName() after start().");
}
#else
std::string readId(const fs::path& file) {
    std::ifstream stream(file);
    std::string value;
    stream >> value;
    return value;
}

std::string gpuName(std::string vendor, std::string device) {
    vendor = vendor.size() == 6 ? vendor.substr(2) : "0000";
    device = device.size() == 6 ? device.substr(2) : "0000";
    std::string brand, name;
    for (auto path : {"/usr/share/hwdata/pci.ids", "/usr/share/misc/pci.ids", "/usr/share/pci.ids"}) {
        std::ifstream file(path);
        if (!file) continue;
        std::string line;
        while (std::getline(file, line)) {
            if (line.empty() || line[0] == '#') continue;
            if (line[0] != '\t') {
                if (!brand.empty()) break;
                if (line.compare(0, 6, vendor + "  ") == 0) brand = line.substr(6);
            } else if (!brand.empty() && line.compare(1, 4, device) == 0 && line.size() >= 7) {
                name = line.substr(7);
                break;
            }
        }
        if (!brand.empty()) break;
    }
    if (vendor == "10de") brand = "NVIDIA";
    if (vendor == "1002" || vendor == "1022") brand = "AMD";
    if (vendor == "8086") brand = "Intel";
    if (name.empty()) return brand.empty() ? "GPU " + vendor + ":" + device :
                                             brand + " GPU (device " + device + ")";
    auto start = name.rfind('[');
    if (name.back() == ']' && start != std::string::npos)
        name = name.substr(start+1, name.size()-start-2);
    auto same = [](unsigned char a, unsigned char b) { return std::tolower(a) == std::tolower(b); };
    if (name.size() >= brand.size() && std::equal(brand.begin(), brand.end(), name.begin(), same)) return name;
    return brand + " " + name;
}

// Do not assume that adapter 1 is discrete or that boot_vga means integrated.
// Prefer hardware evidence over the PCI name, which may be absent.
int discreteRank(const fs::path& dir,const std::string& driver,const std::string& name) {
    if (driver=="nvidia" || driver=="nouveau") return 3;
    if (driver=="amdgpu" || driver=="radeon") {
        auto vram=readId(dir/"mem_info_vram_total");
        if (!vram.empty() && std::strtoull(vram.c_str(),nullptr,10)>1073741824ULL) return 2;
        if (name.find("Radeon RX")!=std::string::npos) return 2;
    }
    if ((driver=="i915" || driver=="xe") && dir.filename().string().find(":00:02.")==std::string::npos
        && (name.find("Arc")!=std::string::npos || name.find("DG2")!=std::string::npos)) return 2;
    return 0;
}

std::vector<Gpu> listGpus() {
    std::vector<Gpu> gpus;
    std::error_code ec;
    for (fs::directory_iterator it("/sys/bus/pci/devices", ec), end; !ec && it != end; it.increment(ec)) {
        const auto& dir = it->path();
        if (readId(dir/"class").compare(0, 4, "0x03") != 0) continue;
        std::error_code err;
        auto driver = fs::read_symlink(dir/"driver", err).filename().string();
        if (err || driver.empty() || driver == "vfio-pci" || driver == "pci-stub") continue;
        auto name=gpuName(readId(dir/"vendor"),readId(dir/"device"));
        gpus.push_back({dir.filename().string(),driver,name,readId(dir/"boot_vga")=="1",
                        discreteRank(dir,driver,name)});
    }
    std::sort(gpus.begin(), gpus.end(), [](const Gpu& a, const Gpu& b) {
        return a.boot != b.boot ? a.boot : a.slot < b.slot;
    });
    return gpus;
}

// Keep os.environ and the driver's process environment in sync. Restore the
// user's original values before changing selection, including unset variables.
void selectGpu(const std::vector<Gpu>& gpus, int index, py::dict& backup,bool prefer=false) {
    py::object env = py::module_::import_("os").attr("environ");
    for (auto [key, value] : backup) {
        if (value.is_none()) env.attr("pop")(key, py::none());
        else env[key] = value;
    }
    backup = py::dict();
    if (index < 0) return;
    const auto& gpu = gpus[index];
    auto set = [&](const char* key, const std::string& value) {
        backup[key] = env.attr("get")(key);
        env[key] = value;
    };
    auto egl = [&](const char* path) {
        std::error_code error;
        if (fs::exists(path, error)) set("__EGL_VENDOR_LIBRARY_FILENAMES", path);
    };
    if (gpu.driver == "nvidia") {
        set("__NV_PRIME_RENDER_OFFLOAD", "1");
        set("__GLX_VENDOR_LIBRARY_NAME", "nvidia");
        set("__VK_LAYER_NV_optimus", "NVIDIA_only");
        // Leave other EGL vendors available to the automatic path.
        if (!prefer) egl("/usr/share/glvnd/egl_vendor.d/10_nvidia.json");
    } else {
        std::string slot = gpu.slot;
        for (char& c : slot) if (c == ':' || c == '.') c = '_';
        set("DRI_PRIME", "pci-" + slot);
        if (std::any_of(gpus.begin(), gpus.end(), [](const Gpu& g) { return g.boot && g.driver == "nvidia"; })) {
            set("__GLX_VENDOR_LIBRARY_NAME", "mesa");
            egl("/usr/share/glvnd/egl_vendor.d/50_mesa.json");
        }
    }
}

#endif

std::string describe(py::list self) {
    if (!py::len(self)) return "Available GPUs: none found (the system default is used)";
    std::ostringstream out;
    out << "Available GPUs:";
    py::list tags = self.attr("_tags");
    for (std::size_t i = 0; i < py::len(self); ++i) {
        py::object item = self[i];
        out << "\n  " << i << ": " << py::cast<std::string>(py::str(item));
        if (i < py::len(tags)) out << py::cast<std::string>(tags[i]);
    }
    return out.str();
}
struct Selection {
    int index=-1;
    bool preferred=false;
    py::dict backup;
};
std::weak_ptr<Selection> active;
} // namespace

bool fallbackGpu() {
    auto state=active.lock();
    if (!state || !state->preferred) return false;
    state->preferred=false;
    selectGpu({},-1,state->backup);
    state->index=-1;
    return true;
}

void bindGpu(nanobind::module_& module, const bool& contextActive) {
    // Preserve list indexing, iteration and the numbered V0.15 printout.
    auto builtins = py::module_::import_("builtins");
    py::dict methods;
    methods["__module__"] = module.attr("__name__");
    methods["__str__"] = py::cpp_function(&describe, py::is_method());
    methods["__repr__"] = methods["__str__"];
    py::object listType = builtins.attr("type")("_GPUList", py::make_tuple(builtins.attr("list")), methods);
    module.attr("_GPUList") = listType;
    auto state = std::make_shared<Selection>();
    active=state;
    module.def("setGPU", [listType, &contextActive, state](py::object index) {
        auto gpus = listGpus();
        if (contextActive && !index.is_none())
            throw std::runtime_error("setGPU must be called before start()");
        if (!contextActive) {
            int next = -1;
            bool prefer=py::isinstance<py::str>(index);
            if (prefer) {
                if (py::cast<std::string>(index)!="discrete")
                    throw py::value_error("TRE setGPU() expects 'discrete', an adapter index or None.");
                // WGL follows Windows per-application graphics preferences.
                if (gpus.size()>1) for (int i=0;i<static_cast<int>(gpus.size());++i)
                    if (gpus[i].rank>(next<0?0:gpus[next].rank)) next=i;
            } else if (!index.is_none()) {
                if (py::isinstance<py::bool_>(index) || !PyIndex_Check(index.ptr()))
                    throw py::type_error("setGPU needs 'discrete', an integer GPU index or None");
                auto number = py::steal<py::object>(PyNumber_Index(index.ptr()));
                if (!number.is_valid()) throw py::python_error();
                int overflow = 0;
                long value = PyLong_AsLongAndOverflow(number.ptr(), &overflow);
                if (overflow || value < 0 || static_cast<std::size_t>(value) >= gpus.size())
                    throw py::value_error("GPU does not exist. Use print(setGPU()) to list devices.");
                next = static_cast<int>(value);
            }
            selectGpu(gpus,next,state->backup,prefer);
            state->preferred=prefer && next>=0;
            state->index = next;
        }
        py::list result = py::cast<py::list>(listType());
        py::list tags;
        for (int i = 0; i < static_cast<int>(gpus.size()); ++i) {
            const auto& g = gpus[i];
            result.append(g.name + " (" + g.driver + ", " + g.slot + ")");
            std::string tag = g.boot ? "default" : "";
            if (i == state->index) {
                if (!tag.empty()) tag+=", ";
                tag+=state->preferred?"preferred":"selected";
            }
            tags.append(tag.empty() ? std::string() : "  [" + tag + "]");
        }
        result.attr("_tags") = tags;
        return result;
    }, py::arg("index").none() = py::none());
}
} // namespace blue
