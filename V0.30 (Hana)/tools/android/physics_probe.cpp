// This is a portability probe, not a TRE Python/API implementation.
// Calls the same production physics source linked by desktop TRE.
#include "../../src/Physics.h"
#include <cmath>

extern "C" __attribute__((visibility("default")))
int tre_android_physics_probe(double* out) noexcept {
    if(!out)return 3;
    try {
        using namespace blue::physics;
        Transform falling,floor;
        falling.pos={0,3,0};
        floor.pos={0,-.5,0};
        floor.scale={20,1,20};
        Body ball(falling,{},Type::Dynamic,true,1,true,.5,0,false);
        Body ground(floor,{},Type::Static,false,1,false,.5,0,false);
        World world;
        world.attach(ball);
        world.attach(ground);
        for(int i=0;i<240;++i)world.step(1./120.);
        out[0]=falling.pos[1];
        out[1]=ball.velocity[1];
        out[2]=rayHit(Shape(ball),{0,3,0},{0,-1,0},5);
        return std::abs(out[0]-.5)<1e-5 && std::abs(out[1])<1e-5 &&
            std::abs(out[2]-2.)<1e-5 && world.grounded(ball) ? 0 : 1;
    } catch(...) { return 2; }
}
