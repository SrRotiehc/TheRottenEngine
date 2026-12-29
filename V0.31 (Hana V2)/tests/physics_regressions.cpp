// Check the ray solver against independent geometry and exercise paused
// obstacles in the small, medium and large broad-phase paths.
#include <algorithm>
#include "../src/Physics.h"
#include <iostream>
#include <cassert>
#include <random>
#include <cmath>
using namespace blue::physics;
int main(){
    std::mt19937_64 rng(30);
    std::uniform_real_distribution<double> offset(-1.,1.);
    int checks=0,hits=0;
    for(bool capsule:{false,true})for(double r:{1.,.0001,.01})for(double d:{10.,2e4,1e8}){
        Transform t;t.pos={0.,0.,-d};
        Body target(t,{{},{2*r,capsule?4*r:2*r,2*r}},Type::Static,!capsule,1.,false,0.,0.,false);
        target.capsule=capsule;
        World w;w.attach(target);
        std::vector<RayQuery> rays;
        for(int i=0;i<5000;i++){
            Vec p{offset(rng)*r,offset(rng)*r*(capsule?2:1),0};
            rays.push_back({p,{0.,0.,-1.},d*2});
        }
        auto batch=w.raycastBatch(rays);
        assert(batch.size()==rays.size());
        for(size_t i=0;i<rays.size();++i){
            auto& q=rays[i];
            auto hit=w.raycast(q.origin,q.direction,q.distance,q.mask);
            // For a Z ray, the transverse distance is measured in XY.
            // Clamp Y to the central segment before testing rounded caps.
            long double y=std::max(0.,std::abs(q.origin[1])-(capsule?r:0.));
            long double x=q.origin[0],rr=(long double)r*r;
            bool expected=x*x+y*y<=rr;
            assert(bool(hit.first)==expected);
            assert(batch[i]==hit);
            if(expected){
                long double real=(long double)d-std::sqrt(rr-x*x-y*y);
                assert(std::abs(real-hit.second)<(1e-12+1.e-15*d));
                ++hits;
            }
            ++checks;
        }
        w.detach(target);
    }
    for(const auto kind:{Type::Static,Type::Kinematic,Type::Dynamic})for(int n:{0,25,75}){
        std::vector<Transform> ts(n+2);
        std::vector<Body> bodies;
        bodies.reserve(n+2);
        World w;
        for(int i=0;i<n+2;i++){
            ts[i].pos={i==0?0.:i==1?2.:10.*i,0,0};
            auto& b=bodies.emplace_back(ts[i],Bounds{},i==0?Type::Dynamic:i==1?kind:Type::Static,false,1,false,0,0,false);
            b.frozen=i==1;
            w.attach(b);
        }
        auto& wall=bodies[1];auto& mover=bodies[0];
        mover.setVelocity({4.,0.,0.});
        if(kind!=Type::Static){wall.setVelocity({2.,0.,0.});wall.setAngularVelocity({0.,0.,45.});}
        auto v=wall.velocity,s=wall.spin;
        w.step(.75);
        assert(std::abs(ts[0].pos[0]-1.)<1e-7 && ts[1].pos[0]==2.);
        assert(wall.velocity==v && wall.spin==s);
        wall.frozen=false;w.step(.5);
        if(kind!=Type::Static)assert(std::abs(ts[1].pos[0]-3.)<1e-6);
        for(auto& b:bodies)w.detach(b);
    }
    std::cout<<"ORACLE_OK "<<checks<<" "<<hits<<" PAUSE_OK 9"<<std::endl;
}
