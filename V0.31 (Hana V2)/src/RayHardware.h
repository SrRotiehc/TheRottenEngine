#pragma once
#include "RayTrace.h"
#include <string>

namespace blue::hardware {
namespace rt=blue::raytrace;
using Row=std::array<float,4>;
inline Row row(rt::Vec v,double w=0){
    for(double x:v)if(!std::isfinite(x)||std::abs(x)>1000000)
        throw std::invalid_argument("TRE GPU ray coordinates must be within one million units.");
    return {float(v[0]),float(v[1]),float(v[2]),float(w)};
}
inline void pack(const rt::Triangle& t,Row* dst){
    dst[0]=row(t.a);dst[1]=row(t.b);dst[2]=row(t.c);
    dst[3]=row(t.na);dst[4]=row(t.nb);dst[5]=row(t.nc);
    dst[6]=row(t.material.color,t.material.reflectivity);
    dst[7]=row({double(t.material.lit),double(t.material.casts),double(t.material.receives)},t.material.opacity);
}
// The GL uniform array and Vulkan SSBO share this exact vec4 layout.
// The geometry upload and acceleration structures stay valid as lamps move.
struct LightRows {
    std::array<Row,4+3*LocalLightData::capacity> rows{};
    int count=4;
    explicit LightRows(const rt::Settings& s){
        rows[0]=row(s.sun,s.strength);
        rows[1]=row(s.sky,s.exposure);
        rows[2]=row(s.ground,s.specular);
        rows[3]={float(s.gloss),float(s.lamps.count),float(s.gamma),float(s.enabled)};
        for(int i=0;i<s.lamps.count;++i){
            rows[count++]=s.lamps.positions[i];
            rows[count++]=s.lamps.powers[i];
            rows[count++]=s.lamps.axes[i];
        }
    }
};
#ifdef TRE_VULKAN_RAYS
// One device/scene cache owned by the TRE graphics thread. A returned
// mapping is valid through the next dispatch or reset.
const void* dispatch(const std::vector<rt::Triangle>&,std::uint64_t,const rt::Camera&,
                     const rt::Settings&,const std::string&,std::string&,std::string&);
void reset();
#endif
}
