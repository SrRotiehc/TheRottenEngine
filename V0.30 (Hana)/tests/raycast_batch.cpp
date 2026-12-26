#include "../src/Physics.h"
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cmath>
#include <iostream>
#include <memory>
#include <random>
#include <stdexcept>
using namespace blue::physics;
struct Item {
    Transform t;
    Body b;
    Item(Vec p,Type type=Type::Static,bool sphere=false,bool capsule=false):
        b(t,{{},{1,1,1}},type,sphere,1,false,0,0,false){t.pos=p;b.capsule=capsule;}
};
int main(){
    World w;
    std::vector<std::unique_ptr<Item>> items;
    auto add=[&](Vec p,Type type=Type::Static,bool sphere=false,bool capsule=false)->Body&{
        items.push_back(std::make_unique<Item>(p,type,sphere,capsule));
        Body& b=items.back()->b;
        b.queryOrder=items.size();w.attach(b);return b;
    };
    for(int i=0;i<1024;++i)add({double(2*(i%32)),0,double(2*(i/32))});
    std::vector<RayQuery> rays;
    for(int i=0;i<512;++i)
        rays.push_back({{double(2*(i%32)+(i%2)),5,double(2*((i/32)%32))},{0,-1,0},10,~0u});
    auto verify=[&](){
        auto batch=w.raycastBatch(rays);
        assert(batch.size()==rays.size());
        for(std::size_t i=0;i<rays.size();++i){
            const auto& ray=rays[i];
            assert(batch[i]==w.raycast(ray.origin,ray.direction,ray.distance,ray.mask));
        }
    };
    verify();
    auto trial=[&](bool bulk){
        auto begin=std::chrono::steady_clock::now();
        std::vector<RayResult> result;
        if(bulk)result=w.raycastBatch(rays);
        else{
            result.reserve(rays.size());
            for(const auto& ray:rays)result.push_back(w.raycast(ray.origin,ray.direction,ray.distance,ray.mask));
        }
        auto elapsed=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
        int hits=0;
        for(auto [b,d]:result)if(b){++hits;assert(d==4.5);}
        assert(hits==256);
        return elapsed;
    };
    std::vector<double> individual,batch;
    for(int i=0;i<23;++i){
        double a,b;
        if(i%2){b=trial(true);a=trial(false);}
        else {a=trial(false);b=trial(true);}
        if(i>=3){individual.push_back(a);batch.push_back(b);}
    }
    auto median=[](std::vector<double>& t){std::sort(t.begin(),t.end());return (t[9]+t[10])/2;};
    std::cout<<"individual indexed median ms "<<median(individual)
             <<"; native batch median ms "<<median(batch)<<"\n";
    auto& first=items[0]->b;
    auto& dynamic=add({0,0,0},Type::Dynamic);
    rays={{{0,5,0},{0,-1,0},10,1},{{0,0,0},{0,1,0},10,1},{{0,5,0},{0,-1,0},4,1},
          {{0,5,0},{0,-1,0},10,2},{{0,5,0},{0,-1,0},10,0}};
    verify();
    assert(w.raycastBatch(rays)[0].first==&first);
    first.layer=2;dynamic.layer=4;dynamic.collision=false;
    verify();
    first.transform.pos={-5,0,0};first.transform.rot={30,45,7};
    first.transform.scale={2,3,4};first.local.center={1,1,0};first.local.size={3,2,4};
    dynamic.collision=true;dynamic.transform.pos={0,2,0};
    rays.push_back({{-5,10,0},{0,-1,0},20,2});
    rays.push_back({{0,5,0},{0,-1,0},10,4});
    auto& kin=add({-5,0,-10},Type::Kinematic,false,true);
    kin.transform.rot={5,30,35};kin.transform.scale={2,3,1};
    auto& sphere=add({-5,0,10},Type::Dynamic,true);
    sphere.transform.scale={2,3,4};
    rays.push_back({{-5,5,-10},{0,-1,0},10,1});
    rays.push_back({{-5,5,10},{0,-1,0},10,1});
    verify();
    std::mt19937 rng(42);
    std::uniform_real_distribution<double> pos(-20,80),dir(-1,1);
    for(int i=0;i<100;++i){
        auto& b=add({pos(rng),pos(rng),pos(rng)},i%2?Type::Kinematic:Type::Static,i%3==0,i%3==1);
        b.layer=1u<<(i%5);b.collision=i%7!=0;
    }
    for(int block=0;block<12;++block){
        items[block]->t.pos={pos(rng),pos(rng),pos(rng)};
        items[block]->t.rot={float(pos(rng)),float(pos(rng)),float(pos(rng))};
        rays.clear();
        for(int i=0;i<200;++i){
            Vec d{dir(rng),dir(rng),dir(rng)};
            const double n=std::hypot(d[0],d[1],d[2]);for(auto& x:d)x/=n;
            rays.push_back({{pos(rng),pos(rng),pos(rng)},d,double(i+1),i%2?~0u:2u});
        }
        verify();
    }
    w.detach(first);items[0].reset();
    verify();
    for(auto& item:items)if(item){item->t.pos[0]+=1e9;item->t.pos[2]-=1e9;}
    for(auto& ray:rays){ray.origin[0]+=1e9;ray.origin[2]-=1e9;}
    verify();
    assert(w.raycastBatch({}).empty());
    bool rejected=false;
    try{w.raycastBatch(std::vector<RayQuery>(maxRayBatch+1));}
    catch(const std::invalid_argument&){rejected=true;}
    assert(rejected);
    for(auto& item:items)if(item)w.detach(item->b);
    verify();
}
