#include "../src/Physics.h"
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cmath>
#include <iostream>
#include <memory>
#include <random>
using namespace blue::physics;
struct Item{
    Transform t;
    Body b;
    Item(Vec p,Type type=Type::Static,bool sphere=false,bool capsule=false):
        b(t,{{},{1,1,1}},type,sphere,1,false,0,0,false){t.pos=p;b.capsule=capsule;}
};
using Result=std::pair<Body*,double>;
static Result brute(const std::vector<std::unique_ptr<Item>>& items,Vec p,Vec v,double d,uint32_t mask){
    Body* hit=nullptr;
    for(auto& i:items)if(i && i->b.collision && (i->b.layer&mask)){
        double a=rayHit(Shape(i->b),p,v,d);
        if(a>=0 && (!hit || a<d)){hit=&i->b;d=a;}
    }
    return {hit,d};
}
int main(){
    World w;
    std::vector<std::unique_ptr<Item>> items;
    auto add=[&](Vec p,Type t=Type::Static,bool sphere=false,bool capsule=false)->Body&{
        items.push_back(std::make_unique<Item>(p,t,sphere,capsule));
        auto& b=items.back()->b;
        b.queryOrder=items.size();w.attach(b);return b;
    };
    auto check=[&](Vec p,Vec v,double d,uint32_t mask=~0u){
        auto expected=brute(items,p,v,d,mask),actual=w.raycast(p,v,d,mask);
        assert(expected.first==actual.first && std::abs(expected.second-actual.second)<1e-10);
        return actual;
    };
    for(int i=0;i<1024;++i)add({double(2*(i%32)),0,double(2*(i/32))});
    auto bench=[&](bool old){
        std::vector<double> rates;
        for(int block=0;block<23;++block){
            auto begin=std::chrono::steady_clock::now();int hits=0;
            for(int i=0;i<512;++i){
                Vec p{double(2*(i%32)+(i%2)),5,double(2*((i/32)%32))};
                auto result=old?brute(items,p,{0,-1,0},10,~0u):w.raycast(p,{0,-1,0},10,~0u);
                if(result.first){++hits;assert(result.second==4.5);}
            }
            assert(hits==256);
            auto ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
            if(block>=3)rates.push_back(ms);
        }
        std::sort(rates.begin(),rates.end());return (rates[9]+rates[10])/2;
    };
    std::cout<<"brute median ms "<<bench(true)<<"; indexed median ms "<<bench(false)<<"\n";
    Body& first=items[0]->b;
    Body& tie=add({0,0,0},Type::Dynamic);
    assert(check({0,5,0},{0,-1,0},10).first==&first);
    first.collision=false;
    assert(check({0,5,0},{0,-1,0},10).first==&tie);
    first.collision=true;
    first.layer=2;tie.layer=4;
    assert(check({0,5,0},{0,-1,0},10,4).first==&tie);
    assert(check({0,0,0},{1,0,0},10,2).second==0);
    first.transform.pos={-100,0,0};
    first.transform.rot={25,45,15};first.transform.scale={2,3,4};
    first.local.center={0,1,0};first.local.size={2,3,4};
    check({-100,10,0},{0,-1,0},20,2);
    auto& capsule=add({-30,0,0},Type::Static,false,true);
    capsule.local.size={1,5,1};capsule.transform.rot={5,30,35};
    auto& sphere=add({-30,5,0},Type::Static,true);
    sphere.transform.scale={1,2,3};sphere.layer=8;
    assert(check({-30,10,0},{0,-1,0},20,8).first==&sphere);
    sphere.transform.pos={-30,-3,0};sphere.sphere=false;
    check({-30,10,0},{0,-1,0},20);
    auto& kin=add({-30,10,0},Type::Kinematic);
    kin.transform.pos={-30,9,0};
    check({-30,10,0},{0,-1,0},20);
    std::mt19937 rng(77);
    std::uniform_real_distribution<double> pos(-80,100),rot(0,360),direction(-1,1);
    for(int i=0;i<100;++i){
        auto& b=add({pos(rng),pos(rng),pos(rng)},i%3==0?Type::Kinematic:Type::Static,i%3==1,i%3==2);
        b.transform.rot={float(rot(rng)),float(rot(rng)),float(rot(rng))};
        b.transform.scale={2,3,4};
        b.layer=1u<<(i%5);b.collision=i%7!=0;
    }
    for(int i=0;i<2000;++i){
        if(i%10==0){auto& b=items[i%items.size()]->b;b.transform.pos={pos(rng),pos(rng),pos(rng)};}
        if(i%50==0){auto& b=items[i%items.size()]->b;b.transform.rot={float(rot(rng)),float(rot(rng)),float(rot(rng))};}
        Vec v{direction(rng),direction(rng),direction(rng)};
        auto n=std::hypot(v[0],v[1],v[2]);for(auto& x:v)x/=n;
        check({pos(rng),pos(rng),pos(rng)},v,200,i%2?~0u:7u);
    }
    w.detach(first);items[0].reset();
    check({0,5,0},{0,-1,0},10);
    for(auto& item:items)if(item){item->t.pos[0]+=1e9;item->t.pos[2]-=1e9;}
    check({1e9,5,-1e9},{0,-1,0},10);
    for(auto& item:items)if(item)w.detach(item->b);
    items.clear();assert(!check({0,0,0},{1,0,0},1).first);
}
