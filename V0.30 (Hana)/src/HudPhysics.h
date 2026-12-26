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
    // Hud owns these references and removes its sprite before unloading the canvas.
    const Canvas* canvas;
    const bool& naturalSize;
    XY initialCenter{};
    float initialAngle=0;
    phys::Transform pose;
    std::optional<XY> size;
    phys::Body body;

    Sprite(blue::HudGeometry& hud,const Canvas* image,const bool& automaticSize,
           phys::Type kind,bool round,double mass,bool gravity,
           double friction,double bounce,bool sensor,std::optional<XY> dimensions,XY offset)
      : source(hud), canvas(image), naturalSize(automaticSize), size(dimensions),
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
        if (canvas && naturalSize && !canvas->closed)
            source.size={double(canvas->width),double(canvas->height)};
        if (!source.rot && !source.direction) {
            initialCenter={source.pos[0]+source.size[0]*.5,source.pos[1]+source.size[1]*.5};
            pose.rot[2]=0;
        } else {
            auto t=source.transform();
            initialCenter=t.center;
            pose.rot[2]=float(-std::atan2(t.sine,t.cosine)*180/pi_val);
        }
        initialAngle=pose.rot[2];
        pose.pos=vec(initialCenter);
        auto dims=size.value_or(source.size);
        body.local.size={dims[0],dims[1],0};
    }
    void commit() {
        // Y grows downward in screen space. Preserve the line's intrinsic
        // direction and compensate for a custom drawing pivot.
        auto center=initialCenter;
        if (pose.rot[2]!=initialAngle) {
            source.rot=wrapAngle(source.rot+initialAngle-pose.rot[2]);
            center=source.transform().center;
        }
        for (int i=0;i<2;++i) source.pos[i]+=pose.pos[i]-center[i];
    }
};
void sync() { for (auto* s:sprites) s->sync(); }
void step(double dt) {
    // Preserve timestep validation and the fractional clock even with only walls.
    if (!world.hasMovingBodies()) { world.step(dt); return; }
    sync();
    world.step(dt);
    for (auto* s:sprites) if (s->body.type!=phys::Type::Static) s->commit();
}
void reset() { world=defaults(); automatic=true; stepped=false; }
} // namespace hudPhysics
