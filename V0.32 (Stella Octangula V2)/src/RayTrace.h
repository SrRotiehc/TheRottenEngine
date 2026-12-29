#pragma once
// An opt-in CPU triangle ray renderer. Independent of OpenGL, physics and
// Python; default raster rendering never builds, stores or traverses this BVH.
#include "LightData.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <numeric>
#include <atomic>
#include <future>
#include <thread>
#include <stdexcept>
#include <utility>
#include <vector>

namespace blue::raytrace {
using Vec=std::array<double,3>;
inline constexpr std::size_t maxTriangles=200000;
inline constexpr std::size_t maxVertices=600000;
inline constexpr std::size_t maxModels=512;
inline constexpr std::uint64_t maxSamples=2097152;
inline constexpr std::uint64_t workLimit=100000000;

inline Vec add(Vec a,const Vec& b){for(int i=0;i<3;++i)a[i]+=b[i];return a;}
inline Vec sub(Vec a,const Vec& b){for(int i=0;i<3;++i)a[i]-=b[i];return a;}
inline Vec mul(Vec a,double t){for(auto& x:a)x*=t;return a;}
inline double dot(const Vec& a,const Vec& b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
inline Vec cross(const Vec& a,const Vec& b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
inline double norm(const Vec& a){return std::hypot(a[0],a[1],a[2]);}
inline Vec unit(const Vec& a){
    const double length=norm(a);
    if(!(length>0 && std::isfinite(length)))throw std::invalid_argument("TRE ray tracing requires a finite nonzero vector.");
    return {a[0]/length,a[1]/length,a[2]/length};
}
inline Vec normalOr(const Vec& a,const Vec& fallback){
    const double length=norm(a);
    if(!(length>1e-30 && std::isfinite(length)))return fallback;
    return {a[0]/length,a[1]/length,a[2]/length};
}
inline bool finite(const Vec& v){return std::isfinite(v[0])&&std::isfinite(v[1])&&std::isfinite(v[2]);}
inline bool validColor(const Vec& v){return finite(v)&&v[0]>=0&&v[0]<=1&&v[1]>=0&&v[1]<=1&&v[2]>=0&&v[2]<=1;}
struct Material {
    Vec color{1,1,1}; // normalized display RGB
    double reflectivity=0;
    bool lit=true,casts=true,receives=true;
    double opacity=1;
};
struct Triangle {
    Vec a,b,c; // camera-relative world coordinates
    Vec na{},nb{},nc{}; // inverse-transpose transformed vertex normals, or zero
    Material material;
};
struct Camera {
    Vec origin{},right{1,0,0},up{0,1,0},forward{0,0,-1};
    double halfHeight=std::tan(3.14159265358979323846/6),nearDepth=.1,farDepth=5000;
};
struct Settings {
    int width=256,height=256,samples=1,bounces=1;
    Vec light{0,1,0},background{0,0,0};
    bool shadows=true,enabled=true;
    // Legacy explicit direction uses neutral lighting in display RGB.
    // Scene lighting follows the raster shader's linear RGB calculations.
    Vec sun{.8,.8,.8},sky{.2,.2,.2},ground{.2,.2,.2};
    double exposure=1,specular=0,gloss=48,strength=1,gamma=1;
    LocalLightData lamps;
    void neutral(double level){
        if(!(level>=0 && level<=1))throw std::invalid_argument("TRE ray ambient must be in [0,1].");
        sun.fill(1-level);sky.fill(level);ground.fill(level);
    }
};
inline constexpr int maxGpuSide=8192;
inline constexpr std::uint64_t maxGpuPixels=16777216; // 64 MiB of RGBA8
inline void validate(const Settings& s,bool gpu=false){
    const int side=gpu?maxGpuSide:2048;
    const auto budget=gpu?maxGpuPixels:maxSamples;
    if(s.width<1 || s.height<1 || s.width>side || s.height>side ||
       (s.samples!=1 && s.samples!=4 && s.samples!=9 && s.samples!=16) ||
       std::uint64_t(s.width)*s.height*s.samples>budget || s.bounces<0 || s.bounces>3)
        throw std::invalid_argument(gpu?
            "TRE GPU ray tracing requires positive dimensions up to 8192 per side, 16777216 pixels, one sample and 0-2 bounces.":
            "TRE ray tracing image/sample/bounce limits exceeded (2048 per side, samples 1/4/9/16, 2097152 total primary samples, bounces 0-3).");
    if(!validColor(s.background))throw std::invalid_argument("TRE ray tracing background must be in range.");
    if(s.lamps.count<0 || s.lamps.count>LocalLightData::capacity)
        throw std::invalid_argument("TRE invalid object light count.");
    (void)unit(s.light);
}
inline void validate(const Camera& c){
    if(!finite(c.origin) || !finite(c.right) || !finite(c.up) || !finite(c.forward) ||
       !std::isfinite(c.halfHeight) || c.halfHeight<=0 || c.halfHeight>1e6 || !std::isfinite(c.nearDepth) ||
       !std::isfinite(c.farDepth) || c.nearDepth<=0 || c.farDepth<=c.nearDepth ||
       std::abs(norm(c.right)-1)>1e-6 || std::abs(norm(c.up)-1)>1e-6 ||
       std::abs(norm(c.forward)-1)>1e-6 || std::abs(dot(c.right,c.up))>1e-6 ||
       std::abs(dot(c.right,c.forward))>1e-6 || std::abs(dot(c.up,c.forward))>1e-6)
        throw std::invalid_argument("TRE ray tracing camera has an invalid perspective or basis.");
}
class Scene {
    struct Face {
        Vec a,e1,e2,normal,na,nb,nc,center,min,max;
        Material material;
        double parallelEps;
    };
    struct Node {Vec min,max;std::size_t begin,end,left=0,right=0;};
    struct Hit {
        std::size_t index=std::numeric_limits<std::size_t>::max();
        double distance,u=0,v=0;
        bool found()const{return index!=std::numeric_limits<std::size_t>::max();}
    };
    std::vector<Face> faces;
    std::vector<std::size_t> order;
    std::vector<Node> nodes;

    std::size_t build(std::size_t begin,std::size_t end){
        const double inf=std::numeric_limits<double>::infinity();
        Node node{{inf,inf,inf},{-inf,-inf,-inf},begin,end};
        Vec centerMin=node.min,centerMax=node.max;
        for(std::size_t i=begin;i<end;++i){
            const auto& f=faces[order[i]];
            for(int k=0;k<3;++k){
                node.min[k]=std::min(node.min[k],f.min[k]);
                node.max[k]=std::max(node.max[k],f.max[k]);
                centerMin[k]=std::min(centerMin[k],f.center[k]);
                centerMax[k]=std::max(centerMax[k],f.center[k]);
            }
        }
        const auto index=nodes.size();
        nodes.push_back(node);
        if(end-begin>4){
            int axis=0;
            for(int k=1;k<3;++k)if(centerMax[k]-centerMin[k]>centerMax[axis]-centerMin[axis])axis=k;
            const auto mid=begin+(end-begin)/2;
            std::nth_element(order.begin()+begin,order.begin()+mid,order.begin()+end,
                [&](std::size_t a,std::size_t b){
                    if(faces[a].center[axis]!=faces[b].center[axis])return faces[a].center[axis]<faces[b].center[axis];
                    return a<b;
                });
            const auto left=build(begin,mid),right=build(mid,end);
            nodes[index].left=left;nodes[index].right=right;
        }
        return index;
    }
    // Reserve work in small blocks instead of contending for one atomic
    // on every triangle. The limit belongs to the whole image, not a row.
    struct Work {
        std::atomic<std::uint64_t>& remaining;
        unsigned credit=0;
        ~Work(){if(credit)remaining.fetch_add(credit,std::memory_order_relaxed);}
    };
    static void checkWork(Work& work){
        if(!work.credit){
            auto available=work.remaining.load(std::memory_order_relaxed);
            for(;;){
                if(!available)throw std::runtime_error("TRE CPU ray tracing work limit reached; reduce image, samples, bounces or geometry.");
                unsigned take=available>=65536?1024:1;
                if(work.remaining.compare_exchange_weak(available,available-take,std::memory_order_relaxed)){
                    work.credit=take;
                    break;
                }
            }
        }
        --work.credit;
    }
    static bool slab(const Node& node,const Vec& p,const Vec& d,double lo,double hi,double& entry){
        for(int k=0;k<3;++k){
            if(d[k]==0){if(p[k]<node.min[k] || p[k]>node.max[k])return false;continue;}
            double a=(node.min[k]-p[k])/d[k],b=(node.max[k]-p[k])/d[k];
            lo=std::max(lo,std::min(a,b));hi=std::min(hi,std::max(a,b));
            if(hi<lo)return false;
        }
        entry=lo;return true;
    }
    static bool intersect(const Face& face,const Vec& p,const Vec& d,double lo,double hi,double& t,double& u,double& v){
        // Möller–Trumbore, two-sided. Scale the parallel tolerance by
        // triangle area so very small valid triangles remain intersectable.
        const auto h=cross(d,face.e2);
        const double det=dot(face.e1,h);
        if(std::abs(det)<=face.parallelEps)return false;
        const auto s=sub(p,face.a);
        u=dot(s,h)/det;
        if(u<-1e-12 || u>1+1e-12)return false;
        const auto q=cross(s,face.e1);
        v=dot(d,q)/det;
        if(v<-1e-12 || u+v>1+1e-12)return false;
        u=std::clamp(u,0.,1.);v=std::clamp(v,0.,1-u);
        t=dot(face.e2,q)/det;
        return t>=lo && t<=hi && std::isfinite(t);
    }
    Hit nearest(const Vec& p,const Vec& d,double lo,double hi,bool shadow,std::size_t ignore,Work& work)const{
        Hit hit;hit.distance=hi;
        std::array<std::size_t,std::numeric_limits<std::size_t>::digits+1> stack{};
        std::size_t count=0;
        if(!nodes.empty())stack[count++]=0;
        while(count){
            const auto& n=nodes[stack[--count]];
            double entry;
            checkWork(work);
            if(!slab(n,p,d,lo,hit.distance,entry))continue;
            if(n.end-n.begin<=4){
                for(auto j=n.begin;j<n.end;++j){
                    const auto i=order[j];
                    if(i==ignore || faces[i].material.opacity==0 || (shadow&&!faces[i].material.casts))continue;
                    checkWork(work);
                    double t,u,v;
                    if(intersect(faces[i],p,d,lo,hit.distance,t,u,v)&&(!hit.found() || t<hit.distance || (t==hit.distance && i<hit.index))){
                        hit={i,t,u,v};
                        if(shadow && faces[i].material.opacity==1)return hit;
                    }
                }
            }else{
                // Traverse the child whose bounds enter first so a close
                // intersection can prune farther geometry.
                double l=0,r=0;
                const auto& left=nodes[n.left];const auto& right=nodes[n.right];
                checkWork(work);checkWork(work);
                const bool a=slab(left,p,d,lo,hit.distance,l),b=slab(right,p,d,lo,hit.distance,r);
                if(a&&b){
                    if(l<=r){stack[count++]=n.right;stack[count++]=n.left;}
                    else {stack[count++]=n.left;stack[count++]=n.right;}
                }else if(a)stack[count++]=n.left;
                else if(b)stack[count++]=n.right;
            }
        }
        return hit;
    }
    static Vec illuminate(const Settings& s,const Vec& color,const Vec& normal,const Vec& view,
                          const Vec& point,const Vec& light,double sunlight){
        Vec albedo=color,rgb{};
        if(s.gamma!=1)for(double& value:albedo)value=std::pow(value,s.gamma);
        const double t=normal[1]*.5+.5;
        for(int k=0;k<3;++k)rgb[k]=albedo[k]*((1-t)*s.ground[k]+t*s.sky[k]);
        auto addLight=[&](const Vec& dir,const auto& power,double amount){
            if(amount<=0)return;
            double spec=0;
            if(s.specular>0){
                const Vec halfway=normalOr(add(view,dir),Vec{});
                spec=s.specular*std::pow(std::max(0.,dot(normal,halfway)),s.gloss);
            }
            for(int k=0;k<3;++k)rgb[k]+=(albedo[k]+spec)*power[k]*amount;
        };
        addLight(light,s.sun,sunlight);
        for(int i=0;i<s.lamps.count;++i){
            const auto& pos=s.lamps.positions[i];
            const auto& power=s.lamps.powers[i];
            const auto& axis=s.lamps.axes[i];
            const Vec delta=sub({pos[0],pos[1],pos[2]},point);
            const double d2=dot(delta,delta),w=1-d2*pos[3];
            if(w<=0)continue;
            const Vec dir=mul(delta,1/std::sqrt(std::max(1e-20,d2)));
            double weight=w*w*std::max(0.,dot(normal,dir));
            if(power[3]>=-1){
                const double cosine=-dot(dir,{axis[0],axis[1],axis[2]});
                const double f=std::clamp((cosine-power[3])/(axis[3]-power[3]),0.,1.);
                weight*=f*f*(3-2*f);
            }
            addLight(dir,power,weight);
        }
        for(auto& channel:rgb){
            channel=std::clamp(channel*s.exposure,0.,1.);
            if(s.gamma!=1)channel=std::pow(channel,1/s.gamma);
        }
        return rgb;
    }
    Vec trace(const Vec& p,const Vec& d,double lo,double hi,const Settings& s,const Vec& eye,const Vec& light,int bounces,
              std::size_t ignore,Work& work,int& budget)const{
        if(budget--<=0)return s.background;
        const auto hit=nearest(p,d,lo,hi,false,ignore,work);
        if(!hit.found())return s.background;
        const auto& f=faces[hit.index];
        const auto at=add(p,mul(d,hit.distance));
        auto geom=f.normal;
        if(dot(geom,d)>0)geom=mul(geom,-1);
        auto shading=normalOr(add(add(mul(f.na,1-hit.u-hit.v),mul(f.nb,hit.u)),mul(f.nc,hit.v)),geom);
        if(dot(shading,geom)<0)shading=mul(shading,-1);
        if(dot(shading,d)>0)shading=geom;
        // Offset secondary rays along the geometric normal, not a smoothed
        // normal that might point into the surface. Relative precision at
        // far positions matters; use a small scale-aware offset.
        const double bias=1e-8+32*std::numeric_limits<double>::epsilon()*std::max({std::abs(at[0]),std::abs(at[1]),std::abs(at[2])});
        const auto secondary=add(at,mul(geom,bias));
        Vec direct=f.material.color;
        if(f.material.lit && s.enabled){
            double diffuse=dot(geom,light)>0?std::max(0.,dot(shading,light)):0;
            if(diffuse>0 && s.shadows && f.material.receives){
                const double original=diffuse;
                double start=0;
                for(int layer=0;layer<8 && diffuse>0;layer++){
                    const auto h=nearest(secondary,light,start,std::numeric_limits<double>::infinity(),true,hit.index,work);
                    if(!h.found())break;
                    diffuse*=1-faces[h.index].material.opacity;
                    start=h.distance+bias;
                }
                diffuse=original+(diffuse-original)*s.strength;
            }
            direct=illuminate(s,direct,shading,mul(d,-1),sub(at,eye),light,diffuse);
        }
        auto color=direct;
        if(bounces && f.material.reflectivity>0){
            auto reflected=unit(sub(d,mul(shading,2*dot(d,shading))));
            if(dot(reflected,geom)<=0)reflected=unit(sub(d,mul(geom,2*dot(d,geom))));
            const auto indirect=trace(secondary,reflected,0,std::numeric_limits<double>::infinity(),s,eye,light,bounces-1,hit.index,work,budget);
            color=add(mul(direct,1-f.material.reflectivity),mul(indirect,f.material.reflectivity));
        }
        if(f.material.opacity==1)return color;
        const auto behind=trace(p,d,hit.distance+bias,hi,s,eye,light,bounces,hit.index,work,budget);
        return add(mul(color,f.material.opacity),mul(behind,1-f.material.opacity));
    }
public:
    explicit Scene(std::vector<Triangle> triangles){
        if(triangles.size()>maxTriangles)throw std::invalid_argument("TRE CPU ray tracing accepts at most 200000 triangles.");
        faces.reserve(triangles.size());
        for(const auto& t:triangles){
            for(const auto& p:{t.a,t.b,t.c})for(auto x:p)
                if(!std::isfinite(x)||std::abs(x)>1e9)throw std::invalid_argument("TRE ray tracing geometry must be finite and within 1e9 units of the camera.");
            if(!finite(t.na)||!finite(t.nb)||!finite(t.nc)||!validColor(t.material.color)||
               !(t.material.opacity>=0 && t.material.opacity<=1)||
               !std::isfinite(t.material.reflectivity)||t.material.reflectivity<0||t.material.reflectivity>1)
                throw std::invalid_argument("TRE ray tracing material/normal values are invalid.");
            auto e1=sub(t.b,t.a),e2=sub(t.c,t.a);
            auto n=cross(e1,e2);
            const double area=norm(n);
            if(!(area>1e-30))continue; // zero-area mesh faces cannot intersect a ray
            Face f{t.a,e1,e2,unit(n),t.na,t.nb,t.nc,{},{},{},t.material,1e-14*norm(e1)*norm(e2)};
            for(int k=0;k<3;++k){
                f.center[k]=(t.a[k]+t.b[k]+t.c[k])/3;
                const double min=std::min({t.a[k],t.b[k],t.c[k]}),max=std::max({t.a[k],t.b[k],t.c[k]});
                const double pad=1e-12+8*std::numeric_limits<double>::epsilon()*std::max(std::abs(min),std::abs(max));
                f.min[k]=min-pad;f.max[k]=max+pad;
            }
            faces.push_back(f);
        }
        order.resize(faces.size());std::iota(order.begin(),order.end(),std::size_t(0));
        if(!order.empty()){nodes.reserve(2*order.size());build(0,order.size());}
    }
    std::vector<std::uint8_t> render(const Camera& camera,const Settings& settings,unsigned threads=1)const{
        validate(camera);validate(settings);
        const auto light=unit(settings.light);
        const int side=static_cast<int>(std::sqrt(settings.samples));
        const double halfWidth=camera.halfHeight*settings.width/settings.height;
        std::vector<std::uint8_t> image(std::size_t(settings.width)*settings.height*4);
        std::atomic<int> row{0};
        std::atomic<std::uint64_t> remaining{workLimit};
        auto worker=[&]{
            Work work{remaining};
            for(;;){
                int y=row.fetch_add(1,std::memory_order_relaxed);
                if(y>=settings.height)return;
                constexpr std::size_t noIgnore=std::numeric_limits<std::size_t>::max();
                for(int x=0;x<settings.width;++x){
                    Vec color{};
                    for(int sy=0;sy<side;++sy)for(int sx=0;sx<side;++sx){
                        const double u=(2*(x+(sx+.5)/side)/settings.width-1)*halfWidth;
                        const double v=(1-2*(y+(sy+.5)/side)/settings.height)*camera.halfHeight;
                        const auto dir=unit(add(add(camera.forward,mul(camera.right,u)),mul(camera.up,v)));
                        const double forward=dot(dir,camera.forward);
                        int budget=24;
                        const auto rgb=trace(camera.origin,dir,camera.nearDepth/forward,camera.farDepth/forward,
                                             settings,camera.origin,light,settings.bounces,noIgnore,work,budget);
                        color=add(color,rgb);
                    }
                    auto i=(std::size_t(y)*settings.width+x)*4;
                    for(int k=0;k<3;++k)image[i+k]=static_cast<std::uint8_t>(std::lround(255*std::clamp(color[k]/settings.samples,0.,1.)));
                    image[i+3]=255;
                }
            }
        };
#if !defined(TRE_WEB_EXPERIMENT) && !defined(__EMSCRIPTEN__)
        std::vector<std::future<void>> pending;
        auto count=std::min({threads,32u,unsigned(settings.height),
                            1u+unsigned(settings.width*settings.height*settings.samples)/4096u});
        for(unsigned i=1;i<count;++i)pending.emplace_back(std::async(std::launch::async,worker));
        worker();
        for(auto& job:pending)job.get();
#else
        (void)threads;
        worker();
#endif
        return image;
    }
};
} // namespace blue::raytrace
