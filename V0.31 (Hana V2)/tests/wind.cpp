#include "../src/Physics.h"
#include "../src/Air.h"
#include <cassert>
#include <cmath>
#include <iostream>
#include <limits>
using namespace blue::physics;
static void close(double a,double b,double eps=1e-8){assert(std::abs(a-b)<eps);}
static Vec run(int fps,bool planar,double drag, Type type=Type::Dynamic){
    Transform t;
    Body b(t,{},type,true,1.,false,0,0,true);
    b.planar=planar;
    b.airDrag=drag;
    World w;
    w.setWind({10,0,0});
    w.attach(b);
    for(int i=0;i<fps;i++)w.step(1./fps);
    close(b.velocity[1],0);
    close(b.velocity[2],0);
    return {t.pos[0],b.velocity[0],0};
}
int main(){
    double velocity=10*(-std::expm1(-2.));
    double position=10-velocity/2;
    for(bool planar:{false,true}){
        Vec a=run(30,planar,2.),b=run(144,planar,2.);
        close(a[0],position);close(a[1],velocity);
        close(a[0],b[0]);close(a[1],b[1]);
        assert(run(60,planar,0)==Vec{});
        assert(run(60,planar,2,Type::Kinematic)==Vec{});
    }
    auto tiny=airAdvance({1,0,0},{2,0,0},{9,0,0},1e-14,.5);
    close(tiny.velocity[0],2);close(tiny.displacement[0],.75);
    auto fast=airAdvance({1,0,0},{2,0,0},{9,0,0},1e6,1);
    close(fast.velocity[0],9.000002);close(fast.displacement[0],8.999994,1e-6);
    for(double n:{-1.,1e7,std::numeric_limits<double>::infinity(),std::numeric_limits<double>::quiet_NaN()}){
        bool rejected=false;
        try{validAirDrag(n);}catch(const std::invalid_argument&){rejected=true;}
        assert(rejected);
    }
    std::cout<<"WIND_NATIVE_OK\n";
}
