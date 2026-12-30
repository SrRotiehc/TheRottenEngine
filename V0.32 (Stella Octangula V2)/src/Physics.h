#pragma once
#include <array>
#include <memory>
#include <cstddef>
#include <vector>
#include <utility>
#include <cstdint>
#include <unordered_map>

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
struct TriangleMesh;
using MeshCollider=std::shared_ptr<const TriangleMesh>;
MeshCollider buildCollider(const std::vector<float>& vertices,std::size_t stride,
                           const std::vector<std::uint32_t>& indices);
enum class Type { Dynamic, Static, Kinematic };
struct Body {
    Transform& transform;
    std::size_t slot=0;
    void* queryOwner=nullptr; // Optional embedding object, never owned by World.
    std::uint64_t queryOrder=0;
    void (*follow)(void*)=nullptr; // Update a dependent pose from queryOwner after integration.
    Bounds local;
    MeshCollider mesh;
    void useMesh(MeshCollider geometry,bool allowEmpty=false);
    const Type type;
    bool sphere, gravity, sensor, collision=true, planar=false;
    double inverseMass, friction, restitution;
    double airDrag=0;
    Vec velocity{}, force{}, spin{}; // world radians/s, Z only in 2D
    bool rotationLocked;
    bool capsule=false;
    std::uint32_t layer=1,mask=~0u;
    double slopeCos=.5;
    bool controller=false,frozen=false,continuous=false;
    double accel=0,brake=0,rise=0,standing=0;
    Vec wish{};

    Body(Transform& transform, Bounds local, Type type, bool sphere, double mass,
         bool gravity, double friction, double restitution, bool sensor);
    void setVelocity(Vec value);
    void setAngularVelocity(Vec degrees);
    Vec angularVelocity() const;
    void lockRotation(bool lock);
    void setForce(Vec value);
    void impulse(Vec value);
    bool touches(Body& other,bool query=false);
    double solverMassInv() const { return frozen ? 0. : inverseMass; }
    Vec solverVelocity() const { return frozen ? Vec{} : velocity; }
};

struct Shape {
    Body* body;
    Vec center, extent, half;
    std::array<Vec,3> axis{};
    explicit Shape(Body& b);
};

double rayHit(const Shape&,Vec origin,Vec direction,double limit);
bool coneHit(const Shape&,Vec origin,Vec direction,double angle,double distance);
inline std::uint64_t collisionChecks=0;
inline constexpr std::size_t maxRayBatch=65536;
struct RayQuery {
    Vec origin,direction; // normalized direction, as in raycast()
    double distance;
    std::uint32_t mask=~0u;
};
using RayResult=std::pair<Body*,double>;
class World {
    struct Cached { Transform pose; Bounds local; Shape shape; bool sphere,capsule; };
    std::unordered_map<Body*,Cached> fixed;
    Shape shapeOf(Body& b);
    std::vector<Body*> bodies;
    std::size_t movingBodies=0;
    struct RayEntry {
        Transform pose;
        Bounds local;
        Shape shape;
        bool sphere,capsule;
    };
    struct RayNode {
        Vec min,max;
        std::size_t begin,end,left=0,right=0,parent=0;
    };
    bool rayTopologyDirty=true;
    std::vector<RayEntry> rayEntries;
    std::vector<std::size_t> rayMoving,rayLeaves,rayDirty;
    std::vector<unsigned char> pending;
    bool managedQueries=false;
    unsigned refits=0;
    void refitLeaf(std::size_t node);
    std::vector<std::size_t> rayIndices;
    std::vector<RayNode> rayNodes;
    std::size_t buildRayNode(std::size_t begin,std::size_t end);
    void refreshRayTree();
    RayResult raycastPrepared(Vec origin,Vec direction,double distance,std::uint32_t mask);
    std::vector<Shape> shapes;
    std::vector<Shape*> candidates;
    std::vector<std::size_t> nextDynamic;
    std::vector<std::pair<std::size_t,std::size_t>> pairs;
    Vec acceleration{0,-9.81,0};
    Vec windVelocity{};
    double time=0;
    void tick(double dt);
    void solve(double dt,bool linked);
public:
    // Model owns its body, and detaches it before destruction.
    // Native callers may mutate arbitrary transforms. Only the engine binding
    // opts into explicit invalidation, after wiring all static pose writers.
    void manageQueries(){ managedQueries=true; }
    void invalidateQueries(){ rayTopologyDirty=true; }
    void changed(const Body& b){
        if(rayTopologyDirty || b.type!=Type::Static || pending[b.slot])return;
        rayDirty.push_back(b.slot);
        pending[b.slot]=1;
    }
    void attach(Body& body);
    void detach(Body& body);
    bool hasMovingBodies() const { return movingBodies!=0; }
    bool empty() const { return bodies.empty(); }
    void setGravity(Vec v);
    void setWind(Vec v);
    Vec wind() const { return windVelocity; }
    Vec gravity() const { return acceleration; }
    bool grounded(Body& body) const;
    RayResult raycast(Vec origin,Vec direction,double distance,std::uint32_t mask);
    std::vector<RayResult> raycastBatch(const std::vector<RayQuery>& rays);
    void step(double seconds);
    bool tryStep(Body&,Vec motion,double height);
    bool resizeCharacter(Body&,double height);
};
} // namespace blue::physics
