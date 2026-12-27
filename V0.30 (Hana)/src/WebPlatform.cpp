#include "Assets.h"
#include "Gpu.h"
#include "Audio.h"
#include <filesystem>
#include <algorithm>
#include <stdexcept>
namespace blue {
#ifndef TRE_WEB_NATIVE_ASSETS
MeshData loadMesh(const std::string& path,bool materials){
    auto ext=std::filesystem::u8path(path).extension().u8string();
    std::transform(ext.begin(),ext.end(),ext.begin(),[](unsigned char c){return char(std::tolower(c));});
    if(ext==".obj")return loadObj(path,materials);
    throw std::runtime_error("TRE WebGL experiment supports native OBJ and primitives only");
}
Image decodeJpeg(const Bytes&,unsigned){throw std::runtime_error("TRE WebGL experiment has no JPEG decoder");}
Bytes encodeJpeg(const Image&,int){throw std::runtime_error("TRE WebGL experiment has no JPEG encoder");}
namespace audio {
Sound loadSound(const std::string&){throw std::runtime_error("TRE WebGL experiment has no audio decoder");}
}
#endif
bool fallbackGpu(){return false;}
void openGpuLibrary(){}
void closeGpuLibrary(){}
void verifyGpu(const char*,const char*){}
void bindGpu(nanobind::module_& m,const bool&){
    m.def("setGPU",[](nanobind::object source){
        if(!source.is_none())throw std::runtime_error("TRE WebGL experiment cannot select the browser GPU");
        return nanobind::list();
    },nanobind::arg("gpu")=nanobind::none());
}
}
