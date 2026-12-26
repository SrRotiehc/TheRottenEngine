#pragma once
#include <array>
#include <cstddef>
#include <vector>
#include <utility>

namespace blue::physics {
using Vec = std::array<double,3>;
struct Transform {
    Vec pos{};
    std::array<float,3> scale{1,1,1}, rot{};
    std::array<Vec,3> axes() const;
    Vec toWorld(Vec local) const;
};
struct Bounds {
    Vec center{}, size{1,1,1};
    static Bounds fromVertices(const float* vertices, std::size_t count, std::size_t stride);
};
enum class Type { Dynamic, Static, Kinematic };
struct Body {
    Transform& transform;
    std::size_t slot=0;
    Bounds local;
    const Type type;
    bool sphere, gravity, sensor, collision=true, planar=false;
    double inverseMass, friction, restitution;
    Vec velocity{}, force{}, spin{}; // world radians/s, Z only in 2D
    bool rotationLocked;

    Body(Transform& transform, Bounds local, Type type, bool sphere, double mass,
         bool gravity, double friction, double restitution, bool sensor);
    void setVelocity(Vec value);
    void setAngularVelocity(Vec degrees);
    Vec angularVelocity() const;
    void lockRotation(bool lock);
    void setForce(Vec value);
    void impulse(Vec value);
    bool touches(Body& other);
};

struct Shape {
    Body* body;
    Vec center, extent, half;
    std::array<Vec,3> axis{};
    explicit Shape(Body& b);
};

class World {
    std::vector<Body*> bodies;
    std::size_t movingBodies=0;
    std::vector<Shape> shapes;
    std::vector<std::size_t> nextDynamic;
    std::vector<std::pair<std::size_t,std::size_t>> pairs;
    Vec acceleration{0,-9.81,0};
    double time=0;
    void tick(double dt);
    void solve(double dt);
public:
    // Model owns its body, and detaches it before destruction.
    void attach(Body& body);
    void detach(Body& body);
    bool hasMovingBodies() const { return movingBodies!=0; }
    bool empty() const { return bodies.empty(); }
    void setGravity(Vec v);
    Vec gravity() const { return acceleration; }
    bool grounded(Body& body) const;
    void step(double seconds);
};
} // namespace blue::physics
