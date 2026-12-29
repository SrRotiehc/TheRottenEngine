#pragma once
// A weak link keeps attachment chains from owning game objects.
class Model;
struct Attachment {
    enum Mode { Keep, Copy, Face };
    std::weak_ptr<Model> target;
    bool camera=false;
    Mode mode=Keep;
    double distance=0,yaw=0,pitch=0;
    using Angles=std::array<float,3>;
    Angles local{},lastFace{};
    // Compose target * local in the same Rz * Ry * Rx convention used by
    // rendering and physics. Adding Euler components breaks pitch and roll.
    static Angles compose(const Angles& base,const Angles& local,bool inverseBase=false) {
        if (base==Angles{}) return local;
        if (!inverseBase && local==Angles{}) return base;
        phys::Transform parent,child;
        parent.rot=base;
        child.rot=local;
        const auto frame=parent.axes();
        auto axes=child.axes();
        for (auto& v:axes) {
            const auto p=v;
            // The transpose of an orthonormal frame maps world to local.
            for (int i=0;i<3;++i)
                v[i]=inverseBase ? frame[i][0]*p[0]+frame[i][1]*p[1]+frame[i][2]*p[2]
                                 : frame[0][i]*p[0]+frame[1][i]*p[1]+frame[2][i]*p[2];
        }
        const double h=std::hypot(axes[0][0],axes[0][1]);
        auto angle=[](double y,double x){
            return float(wrapAngle(std::atan2(y,x)*180/pi_val));
        };
        // At +/-90 degrees around Y, X and Z describe the same degree of freedom.
        if (h<1e-9)
            return {0,angle(-axes[0][2],h),angle(-axes[1][0],axes[1][1])};
        return {angle(axes[1][2],axes[2][2]),angle(-axes[0][2],h),
                angle(axes[0][1],axes[0][0])};
    }
    static Mode parse(const std::string& mode) {
        if (mode=="keep") return Keep;
        if (mode=="copy") return Copy;
        if (mode=="face") return Face;
        throw py::value_error("TRE attachTo() rotation must be 'keep', 'copy' or 'face'.");
    }
    static phys::Transform cameraPose(const Camera& c) {
        phys::Transform result;
        result.pos=c.pos;
        result.rot={float(wrapAngle(-c.pitch)),float(wrapAngle(-c.yaw)),0};
        if (c.roll!=0) result.rot=compose(result.rot,{0,0,float(wrapAngle(-c.roll))});
        return result;
    }
    // The image plane's front is +Z. Keep text upright, including near the poles.
    static void face(phys::Transform& model,const phys::Vec& target) {
        const double x=target[0]-model.pos[0], y=target[1]-model.pos[1], z=target[2]-model.pos[2];
        const double horizontal=std::hypot(x,z);
        if (!horizontal && !y) return;
        model.rot={float(wrapAngle(-std::atan2(y,horizontal)*180/pi_val)),
                   horizontal?float(wrapAngle(std::atan2(x,z)*180/pi_val)):model.rot[1],0};
    }
};
