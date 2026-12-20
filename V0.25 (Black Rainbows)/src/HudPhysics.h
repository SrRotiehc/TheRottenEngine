#pragma once
// Keep a separate, pixel-space world. Reuse the fixed-step solver with
// planar separating axes, so a deep overlap cannot push a sprite into Z.
namespace hudPhysics {
using XY=blue::Pixel;
inline phys::Vec vec(XY p) { return {p[0],p[1],0}; }
inline auto pair(phys::Vec p) { return std::make_tuple(p[0],p[1]); }
inline phys::World defaults() {
    phys::World w;
    w.setGravity({0,980,0});
    return w;
}
phys::World world=defaults();
bool automatic=true, stepped=false;
struct Sprite;
std::unordered_set<Sprite*> sprites;

struct Sprite {
    blue::HudGeometry& source;
    phys::Transform pose;
    std::optional<XY> size;
    phys::Body body;

    Sprite(blue::HudGeometry& hud,phys::Type kind,bool round,double mass,bool gravity,
           double friction,double bounce,bool sensor,std::optional<XY> dimensions,XY offset)
      : source(hud), size(dimensions),
        body(pose,{vec(offset),{}},kind,round,mass,gravity,friction,bounce,sensor) {
        body.planar=true;
        sync();
        (void)phys::Shape(body);
        sprites.insert(this);
        try { world.attach(body); }
        catch (...) { sprites.erase(this); throw; }
    }
    ~Sprite(){ world.detach(body); sprites.erase(this); }
    void sync() {
        auto t=source.transform();
        pose.pos=vec(t.center);
        pose.rot[2]=float(-std::atan2(t.sine,t.cosine)*180/pi_val);
        auto dims=size.value_or(source.size);
        body.local.size={dims[0],dims[1],0};
    }
    void commit() {
        auto center=source.transform().center;
        for (int i=0;i<2;++i) source.pos[i]+=pose.pos[i]-center[i];
    }
};
void sync() { for (auto* s:sprites) s->sync(); }
void step(double dt) {
    sync();
    world.step(dt);
    for (auto* s:sprites) s->commit();
}
void reset() { world=defaults(); automatic=true; stepped=false; }
} // namespace hudPhysics
