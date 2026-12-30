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
    for(bool planar:{true,false})for(bool ball:{true,false})for(bool blocked:{true,false}){
        World w;
        Transform t,wall; t.pos={-2,0,0};
        Body shot(t,{{},{.04,.04,.04}},Type::Dynamic,ball,1,false,0,0,false);
        Body fixed(wall,{{},{.01,8,8}},Type::Static,false,1,false,0,0,false);
        shot.planar=fixed.planar=planar;
        shot.continuous=true;
        shot.mask=blocked?1:2;
        shot.setVelocity({10000,0,0});
        w.attach(shot);w.attach(fixed);
        w.step(1./120);
        assert(blocked ? std::abs(t.pos[0]+.025)<.001 : t.pos[0]>10);
    }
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
    // Independent triangle tests on a plane with every third tile removed.
    // Nonuniform scale, world rotation and a very large translation exercise
    // the local BVH. Cast rays from both sides and sample away from seams.
    {
        constexpr int n=128;
        std::vector<float> vertices;
        std::vector<std::uint32_t> indices;
        for(int x=0;x<n;++x)for(int z=0;z<n;++z){
            if((x+z)%3==0)continue;
            const auto i=std::uint32_t(vertices.size()/3);
            for(auto p:std::array<std::array<int,2>,4>{{{0,0},{1,0},{1,1},{0,1}}})
                vertices.insert(vertices.end(),{float(x+p[0]),0.f,float(z+p[1])});
            indices.insert(indices.end(),{i,i+1,i+2,i,i+3,i+2});
        }
        Transform t;
        t.scale={1.25f,.4f,2.f};t.rot={15,32,83};t.pos={1e6,2e6,-1e6};
        Body floor(t,{},Type::Static,false,1,false,.5,0,false);
        floor.useMesh(buildCollider(vertices,3,indices));
        World world;world.attach(floor);
        Transform q;
        Body sphere(q,{{},{.3,.3,.3}},Type::Dynamic,true,1,false,0,0,false);
        Vec axis=t.axes()[1];
        for(int x=0;x<n;++x)for(int z=0;z<n;++z){
            auto p=t.toWorld({(x+.4)*t.scale[0],0,(z+.6)*t.scale[2]});
            double sign=(x%2)?-1.:1.;
            Vec origin{},direction{};
            for(int i=0;i<3;++i){
                p[i]+=t.pos[i];
                origin[i]=p[i]+sign*axis[i]*3;
                direction[i]=-sign*axis[i];
                q.pos[i]=p[i]+sign*axis[i]*.1;
            }
            const bool expected=(x+z)%3!=0;
            auto result=world.raycast(origin,direction,5,~0u);
            assert(bool(result.first)==expected);
            if(expected)assert(std::abs(result.second-3.)<1e-7);
            assert(sphere.touches(floor)==expected);
            assert(floor.touches(sphere)==expected);
        }
        std::cout<<"MESH_TILES_OK "<<n*n<<" tests "<<indices.size()/3<<" triangles\n";
    }
    // Coplanar triangles may share a bounding box while separated in-plane.
    {
        Transform a,b;
        Body one(a,{},Type::Static,false,1,false,0,0,false);
        Body two(b,{},Type::Kinematic,false,1,false,0,0,false);
        one.useMesh(buildCollider({0,0,0,3,0,0,0,0,3},3,{0,1,2}));
        two.useMesh(buildCollider({3,0,3,3,0,1,1,0,3},3,{0,1,2}));
        assert(!one.touches(two));
        b.pos={-1,0,-1};
        assert(one.touches(two));
        assert(!coneHit(Shape(one),{2.9,1,2.9},{0,-1,0},5,2));
        assert(coneHit(Shape(one),{1.1,1,1.1},{0,-1,0},5,2));
    }
    std::cout<<"ORACLE_OK "<<checks<<" "<<hits<<" PAUSE_OK 9"<<std::endl;
}
