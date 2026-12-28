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
#ifdef TRE_VULKAN_RAYS
// One device/scene cache owned by the TRE graphics thread. A returned
// mapping is valid through the next dispatch or reset.
const void* dispatch(const std::vector<rt::Triangle>&,std::uint64_t,const rt::Camera&,
                     const rt::Settings&,const std::string&,std::string&,std::string&);
void reset();
#endif
}
