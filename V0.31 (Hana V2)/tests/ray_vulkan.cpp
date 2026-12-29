#include "../src/RayHardware.h"
#include <cassert>
#include <iostream>
using namespace blue::hardware;
int main(int argc,char**){
    rt::Camera camera;
    rt::Settings s;
    s.width=65;s.height=41;
    std::vector<rt::Triangle> scene;
    auto plane=[&](double z,rt::Vec color,double alpha){
        rt::Triangle f{{-2,-2,z},{2,-2,z},{0,2,z}};
        f.material.lit=false;f.material.opacity=alpha;f.material.color=color;
        scene.push_back(f);
    };
    plane(-4,{0,0,1},1);plane(-2,{1,0,0},.5);
    std::string backend,device;
    auto center=[&](int rev,const char* which="vulkan"){
        auto pixels=static_cast<const unsigned char*>(dispatch(scene,rev,camera,s,which,backend,device));
        return pixels?pixels+4*((s.height/2)*s.width+s.width/2):nullptr;
    };
    if(argc>1){
        assert(!center(1,"auto"));
        bool rejected=false;
        try{center(1,"rtx");}catch(const std::runtime_error&){rejected=true;}
        assert(rejected);reset();std::cout<<"VULKAN_FALLBACK_OK\n";return 0;
    }
    auto p=center(1);
    std::cout<<backend<<" "<<device<<" "<<int(p[0])<<" "<<int(p[2])<<std::endl;
    assert(p && std::abs(p[0]-128)<=1 && !p[1] && std::abs(p[2]-128)<=1 && p[3]==255);
    camera.origin[0]=10; p=center(1);
    assert(!p[0] && !p[1] && !p[2]);
    camera.origin={0,0,0};
    scene.back().material.opacity=0; s.width=129; p=center(2);
    assert(!p[0] && !p[1] && p[2]==255);
    scene.clear();plane(-2,{1,0,0},1);scene[0].material.reflectivity=1;
    plane(2,{0,1,0},1);
    p=center(3);assert(!p[0] && p[1]==255 && !p[2]);
    scene.clear();s.background={0,1,0};p=center(4);assert(p[1]==255);
    reset();std::cout<<"VULKAN_RAYS_OK\n";
}
