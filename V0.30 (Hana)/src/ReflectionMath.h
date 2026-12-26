#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>

namespace blue::reflection {
using Vec=std::array<double,3>;
using Basis=std::array<Vec,3>; // right, up, backward (positive eye Z)
inline double dot(Vec a,Vec b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
inline void finite(Vec v){for(auto x:v)if(!std::isfinite(x))throw std::invalid_argument("TRE mirror plane and camera must be finite.");}
struct Plane{
    Vec point,normal;
    Plane(Vec p,Vec n):point(p),normal(n){
        finite(p);finite(n);
        double scale=std::max({std::abs(n[0]),std::abs(n[1]),std::abs(n[2])});
        if(!(scale>0))throw std::invalid_argument("TRE reflection needs a nonzero plane normal.");
        for(auto& x:normal)x/=scale;
        double length=std::hypot(normal[0],normal[1],normal[2]);
        for(auto& x:normal)x/=length;
    }
    double distance(Vec p)const{
        Vec offset{};
        for(int i=0;i<3;++i)offset[i]=p[i]-point[i];
        double d=dot(offset,normal);
        if(!std::isfinite(d))throw std::invalid_argument("TRE mirror plane distance exceeds numeric range.");
        return d;
    }
    Vec reflectPoint(Vec p)const{
        auto d=distance(p);
        // Compute d*n before doubling to avoid unnecessary overflow.
        for(int i=0;i<3;++i)p[i]-=2*(d*normal[i]);
        finite(p);
        return p;
    }
    Vec reflectVector(Vec v)const{
        auto d=dot(v,normal);
        for(int i=0;i<3;++i)v[i]-=2*d*normal[i];
        return v;
    }
    Basis cameraBasis(Basis a)const{
        for(auto& axis:a)axis=reflectVector(axis);
        // Reflection reverses handedness. Keep reflected up and backward,
        // reverse right for a proper camera, then flip X of the output image.
        for(auto& x:a[0])x=-x;
        return a;
    }
};
}
