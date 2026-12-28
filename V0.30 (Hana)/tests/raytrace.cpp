#include "../src/RayTrace.h"
#include <cassert>
#include <chrono>
#include <iostream>
using namespace blue::raytrace;
static Material color(Vec c,bool lit=true,double reflectivity=0){
    Material m;m.color=c;m.lit=lit;m.reflectivity=reflectivity;return m;
}
static void quad(std::vector<Triangle>& faces,double x1,double x2,double y1,double y2,double z,Material m){
    Triangle a{{x1,y1,z},{x2,y1,z},{x2,y2,z},{},{},{},m};
    Triangle b{{x1,y1,z},{x2,y2,z},{x1,y2,z},{},{},{},m};
    faces.push_back(a);faces.push_back(b);
}
static std::array<int,4> pixel(const std::vector<std::uint8_t>& rgba,int w,int x,int y){
    auto i=(std::size_t(y)*w+x)*4;
    return {rgba[i],rgba[i+1],rgba[i+2],rgba[i+3]};
}
int main(){
    Camera camera;
    Settings s;s.width=s.height=33;s.neutral(.2);s.light={1,0,1};s.background={0,0,1};
    auto center=[&](std::vector<Triangle> faces){
        return pixel(Scene(std::move(faces)).render(camera,s),s.width,s.width/2,s.height/2);
    };
    const auto red=color({1,0,0}),green=color({0,1,0},false);
    assert((center({})==std::array<int,4>{0,0,255,255}));
    std::vector<Triangle> wall;quad(wall,-3,3,-3,3,-6,red);
    const auto direct=center(wall);assert(direct[0]==195&&direct[1]==0&&direct[2]==0);
    auto blocked=wall;quad(blocked,.75,1.25,-.25,.25,-5,green);
    auto dark=center(blocked);assert(dark[0]==51&&dark[1]==0&&dark[2]==0);
    s.shadows=false;assert(center(blocked)==direct);s.shadows=true;
    blocked[2].material.casts=blocked[3].material.casts=false;
    assert(center(blocked)==direct);
    blocked[2].material.casts=blocked[3].material.casts=true;
    blocked[0].material.receives=blocked[1].material.receives=false;
    assert(center(blocked)==direct);

    std::vector<Triangle> mirror;quad(mirror,-2,2,-2,2,-4,color({1,0,0},false,1));
    quad(mirror,-2,2,-2,2,2,green);
    // The green triangle lies behind the camera; it is visible only via a
    // real reflected secondary ray. With the bounce disabled we see red.
    assert((center(mirror)==std::array<int,4>{0,255,0,255}));
    s.bounces=0;assert((center(mirror)==std::array<int,4>{255,0,0,255}));s.bounces=1;
    camera.farDepth=3;assert((center(mirror)==std::array<int,4>{0,0,255,255}));camera.farDepth=5000;
    camera.forward={0,0,1};camera.right={-1,0,0};
    assert((center(mirror)==std::array<int,4>{0,255,0,255}));
    camera=Camera{};

    // Real top-down camera projection and smooth normal shading.
    std::vector<Triangle> top;quad(top,-.9,.9,.3,2,-4,green);
    s.width=s.height=64;
    auto rgba=Scene(top).render(camera,s);
    assert((pixel(rgba,64,32,16)==std::array<int,4>{0,255,0,255}));
    assert((pixel(rgba,64,32,48)==std::array<int,4>{0,0,255,255}));
    s.samples=4;
    Scene scene(top);
    assert(scene.render(camera,s)==scene.render(camera,s));
    s.samples=3;bool invalid=false;
    try{scene.render(camera,s);}catch(const std::invalid_argument&){invalid=true;}
    assert(invalid);s.samples=1;

    for(auto size: {std::pair{2560,1440},std::pair{3440,1440},std::pair{3840,2160}}){
        s.width=size.first;s.height=size.second;
        validate(s,true);
        invalid=false;
        try{validate(s);}catch(const std::invalid_argument&){invalid=true;}
        assert(invalid);
    }

    std::vector<Triangle> grid;
    for(int y=0;y<32;++y)for(int x=0;x<32;++x){
        const double u=(x-16)*.22,v=(y-16)*.22;
        quad(grid,u,u+.15,v,v+.15,-6,red);
    }
    s.width=s.height=128;
    auto start=std::chrono::steady_clock::now();
    Scene indexed(grid);
    auto image=indexed.render(camera,s);
    auto elapsed=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    assert(image.size()==128*128*4);
    std::size_t visible=0;
    for(std::size_t i=0;i<image.size();i+=4)if(image[i])++visible;
    assert(visible>2000);
    std::cout<<"RAYTRACE_NATIVE_OK tris "<<grid.size()<<" pixels "<<128*128<<" visible "<<visible<<" time_ms "<<elapsed<<'\n';
}
