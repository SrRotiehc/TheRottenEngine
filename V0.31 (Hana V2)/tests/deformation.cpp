#include "../src/Animation.h"
#include <cassert>
#include <cmath>
#include <stdexcept>
#include <iostream>

using namespace blue;
using namespace blue::anim;
bool near(float a,double b){return std::abs(double(a)-b)<1e-5;}
int main(){
    MeshData mesh;
    mesh.vertices={0,0,0,0,0, 1,0,0,1,0, 0,1,0,0,1};
    mesh.normals={{0,1,0},{0,1,0},{0,1,0}};
    mesh.indices={0,1,2};
    Player p(MeshData(mesh),Rig{});
    auto original=p.vertices(false);
    p.applyDeformation(DeformMode::Wave,.5,0,.25,0);
    auto wave=p.vertices(false);
    assert(near(wave[1][1],.5));
    assert(near(p.source().normals[0][0],-0.7853981633974483/std::hypot(1.,0.7853981633974483)));
    assert(near(p.source().normals[0][1],1/std::hypot(1.,0.7853981633974483)));
    assert(p.source().indices==mesh.indices);
    for(std::size_t i=0;i<3;++i){
        assert(p.source().vertices[i*5+3]==mesh.vertices[i*5+3]);
        assert(p.source().vertices[i*5+4]==mesh.vertices[i*5+4]);
    }
    p.applyDeformation(DeformMode::Wave,.5,0,.25,0);
    assert(p.vertices(false)==wave);
    p.applyDeformation(DeformMode::Twist,90,0);
    auto twist=p.vertices(false);
    assert(near(twist[1][1],0));
    assert(near(p.source().normals[1][1],0) && near(p.source().normals[1][2],1));
    p.applyDeformation(DeformMode::Bend,90,0);
    auto bend=p.vertices(false);
    assert(near(bend[1][0],2/3.14159265358979323846));
    assert(near(bend[1][1],-2/3.14159265358979323846));
    assert(near(p.source().normals[1][0],1) && near(p.source().normals[1][1],0));
    try{p.applyDeformation(DeformMode::Bend,-90,0);assert(false);}
    catch(const std::invalid_argument&){}
    assert(p.vertices(false)==bend);
    assert(p.resetDeformation() && !p.meshModified());
    assert(p.vertices(false)==original && p.source().normals==mesh.normals);
    assert(!p.resetDeformation());

    // Manual edits are distinct from the effect baseline.
    p.setVertex(0,{-.5f,0,0});
    auto manual=p.vertices(false);
    p.applyDeformation(DeformMode::Wave,1,0,0,90);
    assert(near(p.vertices(false)[0][1],1));
    Player clone=p;
    assert(p.resetDeformation() && p.meshModified());
    assert(p.vertices(false)==manual);
    assert(near(clone.vertices(false)[0][1],1));
    p.resetMesh();
    assert(p.vertices(false)==original && !p.meshModified());
    clone.setVertex(0,{0,0,0});
    assert(!clone.resetDeformation());
    clone.resetMesh();
    assert(clone.vertices(false)==original);

    // Tiny curvature remains well conditioned and zero is identity.
    p.applyDeformation(DeformMode::Bend,1e-20,0);
    auto tiny=p.vertices(false);
    for(std::size_t i=0;i<tiny.size();++i)
        for(int axis=0;axis<3;++axis)assert(near(tiny[i][axis],original[i][axis]));
    p.applyDeformation(DeformMode::Bend,0,0);
    assert(p.vertices(false)==original);
    std::cout<<"NATIVE_DEFORMATION_OK\n";
}
