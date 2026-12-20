#pragma once
// A weak link keeps attachment chains from owning game objects.
class Model;
struct Attachment {
    enum Mode { Keep, Copy, Face };
    std::weak_ptr<Model> target;
    bool camera=false;
    Mode mode=Keep;
    double distance=0,yaw=0,pitch=0;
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
