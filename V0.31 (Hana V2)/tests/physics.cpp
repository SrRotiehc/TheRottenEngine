// No window or Python interpreter needed.
#include "../src/Physics.h"
#include <cassert>
#include <cmath>
#include <iostream>

using namespace blue::physics;
static bool close(double a,double b) { return std::abs(a-b)<1e-5; }
int main() {
    {
        Transform a,b;
        Body player(a,{{},{1,2,1}},Type::Dynamic,false,1,true,0,0,false);
        player.capsule=true;
        Body box(b,{},Type::Static,false,1,false,.5,0,false);
        b.pos={.95,1.4,0};
        assert(!player.touches(box));
        b.pos={0,1.4,0};
        assert(player.touches(box));
        player.mask=2;
        assert(!player.touches(box));
        player.mask=~0u;
        assert(close(rayHit(Shape(player),{0,0,3},{0,0,-1},6),2.5));
        assert(close(rayHit(Shape(player),{0,3,0},{0,-1,0},6),2));
        assert(coneHit(Shape(player),{0,0,3},{0,0,-1},15,3));
        assert(!coneHit(Shape(player),{0,0,-3},{0,0,-1},15,3));
        World w;
        b.pos={0,-1.5,0};
        w.attach(box);w.attach(player);
        assert(w.grounded(player));
        assert(w.resizeCharacter(player,1.2) && close(a.pos[1],-.4));
        assert(w.resizeCharacter(player,2) && close(a.pos[1],0));
    }
    {
        World w;
        Transform t,f,step,ceiling;
        Body actor(t,{{},{.5,1,.5}},Type::Dynamic,false,1,true,0,0,false);
        actor.controller=actor.capsule=true;
        actor.accel=actor.brake=50;actor.rise=.2;actor.slopeCos=std::sqrt(.5);
        f.pos={0,-1,0};step.pos={1,-.425,0};ceiling.pos={0,.65,0};
        Body floor(f,{{},{12,1,12}},Type::Static,false,1,false,0,0,false);
        Body stair(step,{{},{1,.15,2}},Type::Static,false,1,false,0,0,false);
        Body top(ceiling,{{},{2,1,2}},Type::Static,false,1,false,0,0,false);
        w.attach(actor);w.attach(floor);w.attach(stair);
        assert(w.resizeCharacter(actor,.55));
        w.attach(top);
        assert(!w.resizeCharacter(actor,1));
        w.detach(top);
        assert(w.resizeCharacter(actor,1));
        actor.wish={2,0,0};
        w.step(.5);
        assert(t.pos[0]>.75 && close(t.pos[1],.15));
        actor.wish={};
        w.step(.1);
        assert(close(actor.velocity[0],0));
    }
    const float points[]={1,2,-3,0,0, 3,4,5,1,1};
    auto bounds=Bounds::fromVertices(points,2,5);
    assert((bounds.center==Vec{2,3,1}) && (bounds.size==Vec{2,2,8}));
    for (int fps:{30,60,120,144,200}) {
        World world;
        Transform t;
        Body ball(t,{},Type::Dynamic,true,2,true,.5,0,false);
        world.attach(ball);
        for(int i=0;i<fps;++i) world.step(1./fps);
        assert(close(t.pos[1],-4.905) && close(ball.velocity[1],-9.81));
        world.detach(ball);
        assert(world.empty());
    }
    World world;
    Transform floorT,boxT,ballT;
    floorT.pos={0,-.5,0};
    floorT.scale={20,1,20};
    boxT.pos={0,2,0};
    ballT.pos={0,4,0};
    Body floor(floorT,{},Type::Static,false,1,false,.7,0,false);
    Body box(boxT,{},Type::Dynamic,false,1,true,.7,0,false);
    Body ball(ballT,{},Type::Dynamic,true,1,true,.7,0,false);
    world.attach(floor); world.attach(box); world.attach(ball);
    for(int i=0;i<10;++i) world.step(1);
    assert(std::abs(boxT.pos[1]-.5)<.0001 && close(ballT.pos[1],1.5));
    assert(world.grounded(box) && world.grounded(ball));
    ball.impulse({0,4,0});
    assert(!world.grounded(ball));
    world.step(.1);
    assert(ballT.pos[1]>1.8);
    world.detach(box);
    ballT.pos={0,2,0};
    ballT.scale={.2f,.2f,.2f};
    ball.setVelocity({0,-100,0});
    floorT.scale={20,.02f,20};
    floorT.pos[1]=-.01;
    world.step(.3);
    assert(close(ballT.pos[1],.1));
    Transform t;
    t.scale={4,.1f,.1f};
    t.rot[2]=45;
    Body bar(t,{},Type::Static,false,1,false,.5,0,false);
    ballT.pos={1,0,0};
    assert(!bar.touches(ball));
    ballT.pos={1,1,0};
    assert(ball.touches(bar) && bar.touches(ball));
    boxT.scale={4,.1f,.1f};
    boxT.rot[2]=45;
    boxT.pos={0,.4,0};
    assert(!box.touches(bar));
    boxT.rot[2]=315;
    assert(box.touches(bar));
    world.detach(floor);
    ballT.scale={1,1,1};
    ballT.pos={0,0,0};
    ball.gravity=false;
    ball.setVelocity({2,0,0});
    ball.restitution=1;
    Transform otherT;
    otherT.pos={2,0,0};
    Body other(otherT,{},Type::Dynamic,true,3,false,.5,0,false);
    world.attach(other);
    world.step(1);
    assert(close(ball.velocity[0],-1) && close(other.velocity[0],1));
    {
        // Attach between ticks and move a static object into the player's path.
        World w;
        Transform walls[20], player;
        std::vector<Body> fixed;
        fixed.reserve(20);
        for (int i=0;i<20;++i) {
            walls[i].pos={double(10+i),0,0};
            fixed.emplace_back(walls[i],Bounds{},Type::Static,false,1,false,0,0,false);
            w.attach(fixed.back());
        }
        w.step(1./240);
        Body actor(player,{},Type::Dynamic,false,1,false,0,0,false);
        actor.setVelocity({1,0,0});
        w.attach(actor);
        w.step(1./240);
        assert(close(player.pos[0],1./120));
        walls[0].pos={1.01,0,0};
        w.step(.05);
        assert(close(player.pos[0],.01) && close(actor.velocity[0],0));
        w.detach(actor);
        w.step(1.);
        w.attach(actor);
        actor.setVelocity({-1,0,0});
        w.step(.1);
        assert(close(player.pos[0],-.09));
    }
    // Solid disk (2D) and sphere (3D) rolling down a 20 degree ramp.
    // Verify the inertia, slip at the contact and independence from frame rate.
    for (bool planar:{false,true}) for (int fps:{30,144}) for (bool grip:{false,true}) {
        World w;
        Transform rampT,roundT;
        const double angle=20*std::acos(-1.)/180, sign=planar?1.:-1.;
        double sn=std::sin(angle), cs=std::cos(angle);
        w.setGravity({0,sign*9.81,0});
        rampT.scale={20,1,10};
        rampT.rot[2]=float(sign*20);
        roundT.pos={sn,-sign*cs,0};
        Body ramp(rampT,{},Type::Static,false,1,false,.7,0,false);
        Body round(roundT,{},Type::Dynamic,true,2,true,grip?.7:0.,0,false);
        ramp.planar=round.planar=planar;
        w.attach(ramp); w.attach(round);
        for (int frame=0;frame<fps;++frame) w.step(1./fps);
        double speed=9.81*sn*(grip?(planar?2./3:5./7):1.);
        assert(close(round.velocity[0],speed*cs) && close(round.velocity[1],sign*speed*sn));
        assert(close(round.spin[2],grip?sign*speed/.5:0));
        assert(close(round.spin[0],0) && close(round.spin[1],0));
        assert((roundT.rot[2]!=0)==grip && w.grounded(round));
        round.lockRotation(true);
        auto rot=roundT.rot;
        w.step(.1);
        assert(round.spin==Vec{} && roundT.rot==rot);
    }
    {
        // Spinning a kinematic body must update its box axes and keep the
        // collider center fixed even with an offset from the visual origin.
        World w;
        Transform t;
        t.rot[0]=90;
        Body rotor(t,{{1,0,0},{4,1,1}},Type::Kinematic,false,1,false,.5,0,false);
        rotor.setAngularVelocity({0,0,90});
        w.attach(rotor);
        w.step(1);
        Shape s(rotor);
        assert(close(s.center[0],1) && close(s.center[1],0));
        assert(close(s.axis[0][1],1) && close(s.axis[1][2],1) && close(s.extent[1],2));
    }
    for (bool planar:{false,true}) {
        // Once the box lands flat, gravity must not keep rocking it
        // between alternating support corners or slide it across the floor.
        World w;
        Transform base,t;
        base.scale={30,1,30};
        base.pos[1]=-.5;
        t.pos[1]=2;
        t.rot[2]=10;
        Body floor(base,{},Type::Static,false,1,false,.5,0,false);
        Body block(t,{},Type::Dynamic,false,1,true,.5,0,false);
        floor.planar=block.planar=planar;
        block.lockRotation(false);
        w.attach(floor); w.attach(block);
        for (int i=0;i<5;++i) w.step(1);
        auto rest=t;
        w.step(1);
        assert(w.grounded(block) && block.spin==Vec{} && close(t.pos[1],rest.pos[1]));
        assert(close(t.pos[0],rest.pos[0]) && rest.rot==t.rot);
    }
    for (bool planar:{false,true}) {
        // An off-center impact tips a free box, while a legacy locked box stays upright.
        for (bool locked:{false,true}) {
            World w;
            Transform a,b;
            a.pos={-1,.4,0};
            Body striker(a,{},Type::Dynamic,true,1,false,0,0,false);
            Body target(b,{},Type::Dynamic,false,1,false,0,0,false);
            striker.planar=target.planar=planar;
            target.lockRotation(locked);
            striker.setVelocity({2,0,0});
            w.attach(striker); w.attach(target);
            w.step(1./60);
            assert(target.velocity[0]>0 && (target.spin[2]<0)==!locked);
            assert((b.rot[2]!=0)==!locked);
        }
    }
    std::cout<<"NATIVE_PHYSICS_OK\n";
}
