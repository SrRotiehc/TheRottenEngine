#include "Physics.h"
#include "Air.h"
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <limits>
#include <numeric>
#include <utility>

namespace blue::physics {
namespace {
constexpr double eps=1e-7;
constexpr double timestep=1./120;
Vec operator+(Vec a,Vec b) { return {a[0]+b[0],a[1]+b[1],a[2]+b[2]}; }
Vec operator-(Vec a,Vec b) { return {a[0]-b[0],a[1]-b[1],a[2]-b[2]}; }
Vec operator*(Vec a,double k) { return {a[0]*k,a[1]*k,a[2]*k}; }
double dot(Vec a,Vec b) { return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]; }
double length(Vec a) { return std::sqrt(dot(a,a)); }
Vec cross(Vec a,Vec b) {
    return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};
}
Vec checked(Vec v) {
    for (double x:v) if (!std::isfinite(x))
        throw std::invalid_argument("Physics vectors must be finite");
    return v;
}
Vec accelerationOf(const Body& b,const Vec& gravity) {
    return b.type==Type::Dynamic
        ? checked(b.force*b.inverseMass+(b.gravity ? gravity : Vec{})) : Vec{};
}
struct Contact {
    Vec normal{}; // from a to b
    double depth=0;
    Vec point{}; // World-space witness for a triangle contact.
    double surfaceTop=0;
};
bool overlaps(const Shape& a,const Shape& b) {
    for (int i=0;i<3;++i)
        if (std::abs(b.center[i]-a.center[i])>a.extent[i]+b.extent[i]+eps) return false;
    return true;
}
double projection(const Shape& shape, Vec n) {
    double radius=0;
    for(int i=0;i<3;++i) radius+=shape.half[i]*std::abs(dot(shape.axis[i],n));
    return radius;
}
// Separating axes are the six face normals and the nine edge cross products.
bool boxes(const Shape& a,const Shape& b,Contact& c) {
    Vec delta=b.center-a.center;
    c.depth=INFINITY;
    const int dims=a.body->planar?2:3;
    if (a.body->transform.rot==std::array<float,3>{} && b.body->transform.rot==std::array<float,3>{}) {
        // With no rotations the 15 separating axes reduce to X, Y and Z.
        for (int i=0;i<dims;++i) {
            double depth=a.half[i]+b.half[i]-std::abs(delta[i]);
            if (depth < -eps) return false;
            if (depth<c.depth) {
                c={Vec{},depth};
                c.normal[i]=delta[i]<0 ? -1 : 1;
            }
        }
        return true;
    }
    auto axis=[&](Vec n) {
        double len=length(n);
        if (len<1e-10) return true;
        n=n*(1/len);
        double d=dot(delta,n);
        double depth=projection(a,n)+projection(b,n)-std::abs(d);
        if (depth < -eps) return false;
        if (depth<c.depth) c={d<0 ? n*(-1) : n,depth};
        return true;
    };
    for(int i=0;i<dims;++i) if(!axis(a.axis[i]) || !axis(b.axis[i])) return false;
    if (dims==2) return true;
    for(auto x:a.axis) for(auto y:b.axis) if(!axis(cross(x,y))) return false;
    return true;
}
bool sphereBox(const Shape& a,const Shape& b,Contact& c) {
    Vec rel=a.center-b.center, nearest{};
    double gap=INFINITY;
    Vec inward{};
    for (int i=0;i<(b.body->planar?2:3);++i) {
        double d=dot(rel,b.axis[i]), half=b.half[i];
        nearest=nearest+b.axis[i]*std::clamp(d,-half,half);
        if (half-std::abs(d)<gap) {
            gap=half-std::abs(d);
            inward=b.axis[i]*(d<0 ? 1 : -1);
        }
    }
    Vec delta=nearest-rel;
    double dist=length(delta), radius=a.extent[0];
    if (dist>radius+eps) return false;
    // Inside a box, push toward the nearest face instead of normalizing zero.
    c=dist>1e-12 ? Contact{delta*(1/dist),radius-dist} : Contact{inward,radius+gap};
    return true;
}
#include "Collision.inl"
} // namespace
#include "MeshCollision.inl"
namespace {
bool contact(const Shape& a,const Shape& b,Contact& c,bool query=false,bool any=false,const Vec* down=nullptr) {
    if(query ? !(a.body->mask & b.body->layer) : !allowed(*a.body,*b.body))return false;
    ++collisionChecks;
    if (!overlaps(a,b)) return false;
    if(a.body->mesh || b.body->mesh)return meshContact(a,b,c,any,down);
    if(a.body->capsule || b.body->capsule){
        if((a.body->capsule||a.body->sphere)&&(b.body->capsule||b.body->sphere))return rounded(a,b,c);
        if(a.body->capsule)return capsuleBox(a,b,c);
        bool hit=capsuleBox(b,a,c);c.normal=c.normal*(-1);return hit;
    }
    if (!a.body->sphere && !b.body->sphere) return boxes(a,b,c);
    if (!b.body->sphere) return sphereBox(a,b,c);
    if (!a.body->sphere) {
        bool hit=sphereBox(b,a,c);
        c.normal=c.normal*(-1);
        return hit;
    }
    Vec d=b.center-a.center;
    double dist=length(d), depth=a.extent[0]+b.extent[0]-dist;
    if (depth < -eps) return false;
    c={dist>1e-12 ? d*(1/dist) : Vec{1,0,0},depth};
    return true;
}
// Apply the inverse inertia tensor in world space. The solver uses radians
// and treats each collider as a uniform solid centered on its own bounds.
Vec inverseInertia(const Shape& s,Vec moment) {
    const Body& b=*s.body;
    if (!b.solverMassInv() || b.rotationLocked) return {};
    if (b.sphere) {
        double r=s.extent[0];
        return moment*((b.planar?2.:2.5)*b.inverseMass/(r*r));
    }
    Vec result{};
    for (int i=b.planar?2:0;i<3;++i) {
        double h=s.half[(i+1)%3], k=s.half[(i+2)%3];
        result=result+s.axis[i]*(3*b.inverseMass*dot(moment,s.axis[i])/(h*h+k*k));
    }
    return result;
}

// Approximate a box contact patch by a point on the incident feature.
// On parallel faces use the center of their overlap, not a remote corner.
Vec boxPoint(const Shape& s,const Shape& other,Vec n) {
    Vec p=s.center;
    for (int i=0;i<(s.body->planar?2:3);++i) {
        Vec axis=s.axis[i];
        double side=dot(n,axis), h=s.half[i];
        if (std::abs(side)>eps) p=p+axis*std::copysign(h,side);
        else {
            double d=dot(other.center-s.center,axis), r=projection(other,axis);
            p=p+axis*(.5*(std::max(-h,d-r)+std::min(h,d+r)));
        }
    }
    return p;
}

// A box resting on a broad fixed face can be supported anywhere inside
// the contact patch. Solve for the center of pressure that arrests rocking.
// Fall back to the edge contact when that point would lie outside either face.
bool supportFace(const Shape& s,const Shape& floor,Vec n) {
    auto& b=*s.body;
    double approach=dot(b.velocity,n);
    if (approach<=1e-10 || (approach>.3 && (b.restitution || floor.body->restitution))) return false;
    int dims=b.planar?2:3;
    auto face=[&](const Shape& box,double tolerance) {
        for (int i=0;i<dims;++i)
            if (std::abs(dot(box.axis[i],n))>=1.-tolerance) return i;
        return -1;
    };
    int i=face(s,5e-7), j=face(floor,1e-10);
    if (i<0 || j<0) return false;
    Vec slide=b.velocity-n*approach;
    double slip=length(slide);
    double limit=approach*std::sqrt(b.friction*floor.body->friction);
    Vec friction=slip>limit ? slide*(limit/slip) : slide;
    // Angular momentum per unit mass, ignoring twist about the face normal.
    Vec twist=n*dot(b.spin,n), momentum{};
    for (int k=b.planar?2:0;k<3;++k) {
        double u=s.half[(k+1)%3],v=s.half[(k+2)%3];
        momentum=momentum+s.axis[k]*((u*u+v*v)*dot(s.axis[k],b.spin-twist)/3.);
    }
    Vec offset=(cross(n,momentum)+friction*s.half[i])*(1/approach);
    Vec r=n*s.half[i]+offset, other=(s.center-floor.center)+r;
    for (int k=0;k<dims;++k) {
        if (k!=i && std::abs(dot(s.axis[k],r))>s.half[k]) return false;
        if (k!=j && std::abs(dot(floor.axis[k],other))>floor.half[k]) return false;
    }
    b.velocity=slide-friction;
    b.spin=twist;
    return true;
}

bool resolve(Shape& a,Shape& b,const Contact& c) {
    auto& x=*a.body;
    auto& y=*b.body;
    const double mx=x.solverMassInv(),my=y.solverMassInv(),sum=mx+my;
    if (!sum) return false;
    Vec n=c.normal;
    // Steep faces act like walls for an upright controller. Resolve the
    // penetration horizontally so forward input cannot propel it uphill.
    double depth=c.depth;
    double horizontal=std::hypot(n[0],n[2]);
    if(horizontal>1e-5 && ((x.controller && mx && !my && n[1]<0 && -n[1]<x.slopeCos) ||
                           (y.controller && my && !mx && n[1]>0 && n[1]<y.slopeCos))){
        n={n[0]/horizontal,0,n[2]/horizontal};
        depth/=horizontal;
    }
    auto move=[](Shape& s,Vec shift) {
        s.center=s.center+shift;
        s.body->transform.pos=s.body->transform.pos+shift;
    };
    const bool overlap=c.depth>1e-10;
    if (overlap) {
        auto offset=n*(depth/sum);
        move(a,offset*(-mx));
        move(b,offset*my);
    }
    // Keep the linear path cheap for characters and legacy box scenes.
    if ((x.rotationLocked || x.frozen) && (y.rotationLocked || y.frozen)) {
        Vec relative=y.solverVelocity()-x.solverVelocity();
        double speed=dot(relative,n);
        if (speed>=-1e-10) return overlap;
        double bounce=speed<-.3 ? std::max(x.restitution,y.restitution) : 0;
        double impulse=-(1+bounce)*speed/sum;
        Vec tangent=relative-n*speed;
        double slip=length(tangent);
        Vec change=n*impulse;
        if (slip>1e-12)
            change=change-tangent*std::min(1/sum,std::sqrt(x.friction*y.friction)*impulse/slip);
        x.velocity=x.velocity-change*mx;
        y.velocity=y.velocity+change*my;
        return true;
    }
    Vec ra{},rb{};
    if (x.sphere) {
        ra=n*a.extent[0];
        rb=y.sphere ? n*(-b.extent[0]) : (a.center-b.center)+ra;
    } else if (y.sphere) {
        rb=n*(-b.extent[0]);
        ra=(b.center-a.center)+rb;
    } else if(x.mesh || y.mesh){
        ra=c.point-a.center;
        rb=c.point-b.center;
    }else{
        if ((y.type==Type::Static || y.frozen) && supportFace(a,b,n)) return true;
        if ((x.type==Type::Static || x.frozen) && supportFace(b,a,n*(-1))) return true;
        Vec pa=boxPoint(a,b,n), pb=boxPoint(b,a,n*(-1));
        // Favor a vertex over a face, including when a corner hits a floor.
        auto face=[&](const Shape& s) {
            for (auto axis:s.axis) if (std::abs(dot(axis,n))>1.-1e-10) return true;
            return false;
        };
        bool fa=face(a),fb=face(b);
        Vec point=fa==fb ? (pa+pb)*.5 : (fa?pb:pa);
        ra=point-a.center;
        rb=point-b.center;
    }
    auto relative=[&]() {
        return (y.frozen ? Vec{} : y.velocity+cross(y.spin,rb))
              -(x.frozen ? Vec{} : x.velocity+cross(x.spin,ra));
    };
    // A unit impulse changes both center velocity and velocity at the contact.
    auto apply=[&](Vec dir,double target,double limit) {
        Vec ma=cross(ra,dir), mb=cross(rb,dir);
        Vec wa=inverseInertia(a,ma), wb=inverseInertia(b,mb);
        double effective=sum+dot(ma,wa)+dot(mb,wb);
        double amount=std::min(target/effective,limit);
        x.velocity=x.velocity-dir*(amount*mx);
        y.velocity=y.velocity+dir*(amount*my);
        x.spin=x.spin-wa*amount;
        y.spin=y.spin+wb*amount;
        return amount;
    };
    double speed=dot(relative(),n);
    if (speed>=-1e-10) return overlap;
    double bounce=speed<-.3 ? std::max(x.restitution,y.restitution) : 0;
    double impulse=apply(n,-(1+bounce)*speed,INFINITY);
    if (x.friction && y.friction) {
        Vec v=relative();
        Vec tangent=v-n*dot(v,n);
        double slip=length(tangent);
        if (slip>1e-12)
            apply(tangent*(-1/slip),slip,std::sqrt(x.friction*y.friction)*impulse);
    }
    return true;
}

void integrateSpin(Shape& s,double dt) {
    Body& b=*s.body;
    const double rate=std::hypot(b.spin[0],b.spin[1],b.spin[2]);
    if (rate<1e-12) return;
    const double angle=rate*dt;
    constexpr double degrees=180./3.14159265358979323846;
    auto wrap=[](double value) {
        double r=std::fmod(value,360.);
        float f=float(r<0?r+360.:r);
        return f>=360 ? 0.f : f;
    };
    auto& rot=b.transform.rot;
    if (b.planar) {
        rot[2]=wrap(rot[2]+b.spin[2]*dt*degrees);
    } else {
        // Compose the world-space increment with the current orientation.
        // Adding Euler components directly gives the wrong axis after a turn.
        Vec axis=b.spin*(1/rate);
        double sn=std::sin(angle),cs=std::cos(angle);
        auto axes=s.axis;
        for (auto& v:axes) v=v*cs+cross(axis,v)*sn+axis*(dot(axis,v)*(1-cs));
        double h=std::hypot(axes[0][0],axes[0][1]);
        rot[1]=wrap(std::atan2(-axes[0][2],h)*degrees);
        if (h<1e-9) {
            rot[0]=0;
            rot[2]=wrap(std::atan2(-axes[1][0],axes[1][1])*degrees);
        } else {
            rot[0]=wrap(std::atan2(axes[1][2],axes[2][2])*degrees);
            rot[2]=wrap(std::atan2(axes[0][1],axes[0][0])*degrees);
        }
    }
    // Keep the center of mass fixed for imported meshes and custom offsets.
    Vec center=s.center;
    s=Shape(b);
    b.transform.pos=b.transform.pos+(center-s.center);
    s.center=center;
}
} // namespace

Bounds Bounds::fromVertices(const float* p,std::size_t count,std::size_t stride) {
    if (!count || stride<3) throw std::invalid_argument("Empty collision geometry");
    Vec lo{p[0],p[1],p[2]},hi=lo;
    for(std::size_t i=1;i<count;++i) for(int j=0;j<3;++j) {
        double v=p[i*stride+j];
        lo[j]=std::min(lo[j],v);
        hi[j]=std::max(hi[j],v);
    }
    return {(lo+hi)*.5,hi-lo};
}

Body::Body(Transform& t,Bounds b,Type kind,bool round,double mass,bool gravityOn,
           double mu,double bounce,bool trigger)
    : transform(t),local(b),type(kind),sphere(round),gravity(gravityOn),sensor(trigger),
      inverseMass(0),friction(mu),restitution(bounce),
      rotationLocked(kind==Type::Static || (kind==Type::Dynamic && !round)) {
    if (!(mass>0 && std::isfinite(mass) && std::isfinite(1/mass)))
        throw std::invalid_argument("Mass must be positive and finite");
    if (!(mu>=0 && mu<=1 && bounce>=0 && bounce<=1))
        throw std::invalid_argument("Friction and restitution must be between 0 and 1");
    if (kind==Type::Dynamic) inverseMass=1/mass;
    checked(local.center);
    for(double x:checked(local.size)) if (x<0) throw std::invalid_argument("Invalid collider size");
}
void Body::setVelocity(Vec v) {
    if (type==Type::Static) throw std::invalid_argument("Static bodies cannot move by velocity");
    velocity=checked(v);
}
void Body::setAngularVelocity(Vec degrees) {
    if (type==Type::Static) throw std::invalid_argument("Static bodies cannot spin");
    if (planar && (degrees[0] || degrees[1])) throw std::invalid_argument("2D rotation requires the Z axis");
    spin=checked(degrees)*(3.14159265358979323846/180.);
    if (spin!=Vec{}) rotationLocked=false;
}
Vec Body::angularVelocity() const {
    return spin*(180./3.14159265358979323846);
}
void Body::lockRotation(bool lock) {
    if (!lock && type==Type::Static) throw std::invalid_argument("Static bodies cannot spin");
    rotationLocked=lock;
    if (lock) spin={};
}
void Body::setForce(Vec v) {
    if (type!=Type::Dynamic) throw std::invalid_argument("Forces require a dynamic body");
    force=checked(v);
}
void Body::impulse(Vec v) {
    if (type!=Type::Dynamic) throw std::invalid_argument("Impulses require a dynamic body");
    velocity=checked(velocity+checked(v)*inverseMass);
}

// Columns of Rz * Ry * Rx. Movement, rendering and box contacts share
// the same orientation, independent of model size and translation.
std::array<Vec,3> Transform::axes() const {
    if (rot==std::array<float,3>{}) return {Vec{1,0,0},Vec{0,1,0},Vec{0,0,1}};
    constexpr double radians=3.14159265358979323846/180;
    double x=rot[0]*radians,y=rot[1]*radians,z=rot[2]*radians;
    double cx=std::cos(x),cy=std::cos(y),cz=std::cos(z);
    double sx=std::sin(x),sy=std::sin(y),sz=std::sin(z);
    std::array<Vec,3> axis;
    axis[0]={cz*cy,sz*cy,-sy};
    axis[1]={cz*sy*sx-sz*cx,sz*sy*sx+cz*cx,cy*sx};
    axis[2]={cz*sy*cx+sz*sx,sz*sy*cx-cz*sx,cy*cx};
    return axis;
}
Vec Transform::toWorld(Vec local) const {
    if (rot==std::array<float,3>{}) return local;
    const auto a=axes();
    return a[0]*local[0]+a[1]*local[1]+a[2]*local[2];
}

#include "Queries.inl"
Shape::Shape(Body& b):body(&b),center(checked(b.transform.pos)),extent{} {
    auto& t=b.transform;
    if (!b.capsule && t.rot==std::array<float,3>{}) {
        for (int i=0;i<3;++i) {
            if (!(std::isfinite(t.scale[i]) && t.scale[i]>0))
                throw std::invalid_argument("Invalid physics transform");
            axis[i][i]=1;
            center[i]+=b.local.center[i]*t.scale[i];
            double size=b.local.size[i]*t.scale[i];
            extent[i]=half[i]=size>0 ? size*.5 : .01;
        }
        if (b.sphere) extent.fill(*std::max_element(half.begin(),half.end()));
        checked(center);
        checked(extent);
        return;
    }
    axis=t.axes();
    for (int i=0;i<3;++i) {
        if (!(std::isfinite(t.scale[i]) && t.scale[i]>0 && std::isfinite(t.rot[i])))
            throw std::invalid_argument("Invalid physics transform");
        center=center+axis[i]*(b.local.center[i]*t.scale[i]);
        double size=b.local.size[i]*t.scale[i];
        half[i]=size>0 ? size*.5 : .01; // Give zero-thickness planes a finite collision surface.
        for(int j=0;j<3;++j) extent[j]+=half[i]*std::abs(axis[i][j]);
    }
    if (b.sphere) extent.fill(*std::max_element(half.begin(),half.end()));
    if(b.capsule){
        auto path=spine(*this);
        for(int i=0;i<3;i++)extent[i]=std::abs(path[i])+radiusOf(*this);
    }
    checked(center);
    checked(extent);
}
bool Body::touches(Body& other,bool query) {
    if (&other==this || !collision || !other.collision) return false;
    Contact c;
    return contact(Shape(*this),Shape(other),c,query,true);
}
void World::attach(Body& b) {
    b.slot=bodies.size();
    bodies.push_back(&b);
    rayTopologyDirty=true;
    if (b.type!=Type::Static) ++movingBodies;
}
void World::detach(Body& b) {
    fixed.erase(&b);
    if (b.slot>=bodies.size() || bodies[b.slot]!=&b) return;
    bodies[b.slot]=bodies.back();
    bodies[b.slot]->slot=b.slot;
    bodies.pop_back();
    rayTopologyDirty=true;
    if (b.type!=Type::Static) --movingBodies;
    shapes.clear();
    pairs.clear();
    if (bodies.empty()) time=0;
}
// Build once for both moving and fixed bodies. Body slots stay stable until detach.
std::size_t World::buildRayNode(std::size_t begin,std::size_t end){
    RayNode node; node.begin=begin;node.end=end;
    node.min.fill(std::numeric_limits<double>::infinity());
    node.max.fill(-std::numeric_limits<double>::infinity());
    for(std::size_t i=begin;i<end;++i){
        const Shape& s=rayEntries[rayIndices[i]].shape;
        for(int axis=0;axis<3;++axis){
            const double c=s.center[axis],r=s.extent[axis];
            const double pad=eps+32*std::numeric_limits<double>::epsilon()*std::max(std::abs(c),r);
            node.min[axis]=std::min(node.min[axis],c-r-pad);
            node.max[axis]=std::max(node.max[axis],c+r+pad);
        }
    }
    auto index=rayNodes.size();
    rayNodes.push_back(node);
    if(end-begin>4){
        int axis=0;
        for(int i=1;i<3;++i)
            if(node.max[i]-node.min[i]>node.max[axis]-node.min[axis])axis=i;
        const auto middle=begin+(end-begin)/2;
        std::nth_element(rayIndices.begin()+begin,rayIndices.begin()+middle,rayIndices.begin()+end,
            [&](std::size_t a,std::size_t b){
                return rayEntries[a].shape.center[axis]<rayEntries[b].shape.center[axis];
            });
        const auto left=buildRayNode(begin,middle),right=buildRayNode(middle,end);
        rayNodes[index].left=left;rayNodes[index].right=right;
        rayNodes[left].parent=rayNodes[right].parent=index;
    }else for(auto i=begin;i<end;++i)rayLeaves[rayIndices[i]]=index;
    return index;
}
void World::refitLeaf(std::size_t index){
    auto& leaf=rayNodes[index];
    leaf.min.fill(std::numeric_limits<double>::infinity());
    leaf.max.fill(-std::numeric_limits<double>::infinity());
    for(auto i=leaf.begin;i<leaf.end;++i){
        const auto& s=rayEntries[rayIndices[i]].shape;
        for(int k=0;k<3;++k){
            double c=s.center[k],r=s.extent[k];
            double pad=eps+32*std::numeric_limits<double>::epsilon()*std::max(std::abs(c),r);
            leaf.min[k]=std::min(leaf.min[k],c-r-pad);
            leaf.max[k]=std::max(leaf.max[k],c+r+pad);
        }
    }
    while(index){
        index=rayNodes[index].parent;
        auto& p=rayNodes[index];
        auto& l=rayNodes[p.left];auto& r=rayNodes[p.right];
        for(int k=0;k<3;++k){
            p.min[k]=std::min(l.min[k],r.min[k]);
            p.max[k]=std::max(l.max[k],r.max[k]);
        }
    }
}
void World::refreshRayTree(){
    if(!rayTopologyDirty){
        bool modified=false;
        auto update=[&](std::size_t i){
            auto& e=rayEntries[i];
            Body& b=*bodies[i];
            const auto& t=b.transform;
            if(e.pose.pos==t.pos && e.pose.rot==t.rot && e.pose.scale==t.scale &&
               e.local.center==b.local.center && e.local.size==b.local.size &&
               e.sphere==b.sphere && e.capsule==b.capsule)return;
            e={t,b.local,Shape(b),b.sphere,b.capsule};
            refitLeaf(rayLeaves[i]);
            modified=true;
        };
        if(managedQueries){
            for(auto i:rayDirty){update(i);pending[i]=0;}
            for(auto i:rayMoving)update(i);
        }else for(std::size_t i=0;i<bodies.size();++i)update(i);
        rayDirty.clear();
        // Periodically restore spatial locality after long-distance moves.
        if(!modified || ++refits<120)return;
    }
    rayTopologyDirty=true;
    rayEntries.clear();rayMoving.clear();rayNodes.clear();rayDirty.clear();
    pending.assign(bodies.size(),0);rayLeaves.resize(bodies.size());
    rayEntries.reserve(bodies.size());
    for(auto* b:bodies){
        rayEntries.push_back({b->transform,b->local,Shape(*b),b->sphere,b->capsule});
        if(b->type!=Type::Static)rayMoving.push_back(b->slot);
    }
    rayIndices.resize(bodies.size());
    std::iota(rayIndices.begin(),rayIndices.end(),std::size_t(0));
    if(!bodies.empty())buildRayNode(0,bodies.size());
    refits=0;
    rayTopologyDirty=false;
}
RayResult World::raycast(Vec origin,Vec direction,double distance,std::uint32_t mask){
    refreshRayTree();
    return raycastPrepared(origin,direction,distance,mask);
}
std::vector<RayResult> World::raycastBatch(const std::vector<RayQuery>& rays){
    if(rays.size()>maxRayBatch)throw std::invalid_argument("Too many rays in one batch");
    if(rays.empty())return {};
    refreshRayTree();
    std::vector<RayResult> results;
    results.reserve(rays.size());
    for(const auto& ray:rays)
        results.push_back(raycastPrepared(ray.origin,ray.direction,ray.distance,ray.mask));
    return results;
}
RayResult World::raycastPrepared(Vec origin,Vec direction,double distance,std::uint32_t mask){
    Body* hit=nullptr;
    auto test=[&](const Shape& shape){
        Body* b=shape.body;
        if(!b->collision || !(mask&b->layer))return;
        ++collisionChecks;
        const double d=rayHit(shape,origin,direction,distance);
        // Preserve registration-order ties even after body swaps or tree reordering.
        if(d>=0 && (!hit || d<distance ||
           (d==distance && (b->queryOrder<hit->queryOrder ||
             (b->queryOrder==hit->queryOrder && b->slot<hit->slot))))){
            hit=b;distance=d;
        }
    };
    // Fixed depth stack: median splitting means depth <= number of bits
    // in size_t; pending nodes never exceed that depth.
    std::array<std::size_t,std::numeric_limits<std::size_t>::digits+1> stack{};
    std::size_t count=0;
    if(!rayNodes.empty())stack[count++]=0;
    while(count){
        const auto& node=rayNodes[stack[--count]];
        double lo=0,hi=distance;
        bool possible=true;
        for(int i=0;i<3;++i){
            if(direction[i]==0){
                if(origin[i]<node.min[i] || origin[i]>node.max[i]){possible=false;break;}
                continue;
            }
            const double a=(node.min[i]-origin[i])/direction[i],b=(node.max[i]-origin[i])/direction[i];
            lo=std::max(lo,std::min(a,b));hi=std::min(hi,std::max(a,b));
            if(hi<lo){possible=false;break;}
        }
        if(!possible)continue;
        if(node.end-node.begin<=4){
            for(auto i=node.begin;i<node.end;++i)test(rayEntries[rayIndices[i]].shape);
        }else{
            stack[count++]=node.right;stack[count++]=node.left;
        }
    }
    return {hit,distance};
}
void World::setGravity(Vec v) { acceleration=checked(v); }
void World::setWind(Vec v) { windVelocity=checked(v); }
bool World::grounded(Body& b) const {
    if (!b.collision || b.sensor) return false;
    Shape a(b);
    auto gravityLength=length(acceleration);
    Vec down=gravityLength>eps ? acceleration*(1/gravityLength) : Vec{0,b.planar?1.:-1.,0};
    for (Body* p:bodies) {
        if (p==&b || !p->collision || p->sensor) continue;
        Contact c;
        if (contact(a,Shape(*p),c,false,true,&down) && dot(c.normal,down)>=b.slopeCos && dot(b.solverVelocity()-p->solverVelocity(),c.normal)>=-eps)
            return true;
    }
    return false;
}
Shape World::shapeOf(Body& b) {
    if(b.type!=Type::Static)return Shape(b);
    auto it=fixed.find(&b);
    auto& t=b.transform;
    if(it!=fixed.end()){
        auto& old=it->second;
        if(old.pose.pos==t.pos && old.pose.rot==t.rot && old.pose.scale==t.scale &&
           old.local.size==b.local.size && old.local.center==b.local.center &&
           old.sphere==b.sphere && old.capsule==b.capsule)return old.shape;
    }
    return fixed.insert_or_assign(&b,Cached{t,b.local,Shape(b),b.sphere,b.capsule}).first->second.shape;
}
// Upright characters use Y as the vertical axis. Never climb a wall
// whose top or clearance is outside the step budget.
bool World::tryStep(Body& b,Vec motion,double height) {
    if(height<=0)return false;
    Shape probe(b);
    probe.center=probe.center+motion;
    double rise=0;
    for(auto* other:bodies){
        if(other==&b||other->sensor||!other->collision||!allowed(b,*other))continue;
        Shape target=shapeOf(*other);
        Contact c;
        if(!contact(probe,target,c)||c.depth<=eps||-c.normal[1]>=b.slopeCos)continue;
        double h=(other->mesh?c.surfaceTop:target.center[1]+target.extent[1])-probe.center[1]+probe.extent[1];
        if(h>height+eps)return false;
        rise=std::max(rise,h);
    }
    if(rise<=0 || !grounded(b))return false;
    probe.center[1]+=rise;
    for(auto* other:bodies){
        if(other==&b||other->sensor||!other->collision||!allowed(b,*other))continue;
        Contact c;
        if(contact(probe,shapeOf(*other),c)&&c.depth>eps)return false;
    }
    b.transform.pos[1]+=rise;
    return true;
}
bool World::resizeCharacter(Body& b,double height) {
    auto old=b.local.size[1];
    auto delta=.5*(height-old)*b.transform.scale[1];
    b.local.size[1]=height;
    b.transform.pos[1]+=delta;
    if(delta>0)for(auto* other:bodies){
        if(other==&b||other->sensor||!other->collision||!allowed(b,*other))continue;
        Contact c;
        if(contact(Shape(b),shapeOf(*other),c)&&c.depth>eps){
            b.local.size[1]=old;b.transform.pos[1]-=delta;return false;
        }
    }
    return true;
}
void World::step(double seconds) {
    if (!(seconds>=0 && seconds<=1)) throw std::invalid_argument("Physics step must be in [0, 1] seconds");
    if (bodies.empty()) return;
    time+=seconds;
    while (time+timestep*1e-9>=timestep) {
        // Even a static-only world must preserve its fractional time for a
        // body attached between ticks. No transforms need rebuilding yet.
        if (movingBodies) tick(timestep);
        time=std::max(0.,time-timestep);
    }
}
void World::tick(double dt) {
    shapes.clear();
    shapes.reserve(bodies.size());
    double speed=0, width=INFINITY;
    bool linked=false;
    for (auto* b:bodies) {
        if (b->follow) linked=true;
        if(!b->frozen && b->controller){
            Vec delta=b->wish-Vec{b->velocity[0],0,b->velocity[2]};
            double change=(b->wish==Vec{}?b->brake:b->accel)*dt;
            double n=length(delta);
            if(n>change)delta=delta*(change/n);
            b->velocity=b->velocity+delta;
            Vec travel={b->velocity[0]*dt,0,b->velocity[2]*dt};
            if(travel!=Vec{} && b->velocity[1]<=0)tryStep(*b,travel,b->rise);
        }
        shapes.push_back(shapeOf(*b));
        const auto& s=shapes.back();
        if (b->frozen || b->type==Type::Static || b->sensor || !b->collision) continue;
        // A body can start at rest and cross a thin surface within one
        // tick. Bound each substep by both endpoint speeds of free motion.
        Vec end=b->type==Type::Dynamic && b->airDrag>0
            ? checked(airAdvance(b->velocity,accelerationOf(*b,acceleration),windVelocity,b->airDrag,dt).velocity)
            : checked(b->velocity+accelerationOf(*b,acceleration)*dt);
        double edge=!b->sphere && b->spin!=Vec{} ? length(s.half)*length(b->spin) : 0;
        speed=std::max(speed,std::max(length(b->velocity),length(end))+edge);
        width=std::min(width,b->sphere ? s.extent[0] : *std::min_element(s.half.begin(),s.half.begin()+(b->planar?2:3)));
    }
    // Bound the extra cost of fast objects. Extremely fast shots can still tunnel.
    int parts=static_cast<int>(std::clamp(std::ceil(speed*dt/std::max(width,eps)),1.,16.));
    for (int i=0;i<parts;++i) solve(dt/parts,linked);
}
#include "Sweep.inl"
void World::solve(double dt,bool linked) {
    Shape* dynamic=nullptr;
    std::size_t dynamicCount=0;
    for(auto& shape:shapes) {
        auto& b=*shape.body;
        if (b.frozen || b.type==Type::Static || b.follow) continue;
        if (b.inverseMass>0 && b.collision && !b.sensor) {
            dynamic=&shape;
            ++dynamicCount;
        }
        Vec motion;
        if (b.type==Type::Dynamic && b.airDrag>0) {
            auto result=airAdvance(b.velocity,accelerationOf(b,acceleration),windVelocity,b.airDrag,dt);
            motion=checked(result.displacement);
            b.velocity=checked(result.velocity);
        } else {
            Vec delta=accelerationOf(b,acceleration)*dt;
            motion=(b.velocity+delta*.5)*dt;
            b.velocity=checked(b.velocity+delta);
        }
        if(b.continuous && b.collision && !b.sensor && !b.mesh && !b.capsule)
            motion=continuousTravel(shape,shapes,motion);
        b.transform.pos=checked(b.transform.pos+motion);
        shape.center=shape.center+motion;
        if (b.spin!=Vec{}) integrateSpin(shape,dt);
    }
    // A solid attachment must follow its parent before the broad phase,
    // even when the parent appears later in the sorted shape array.
    if (linked) for (auto& shape:shapes) {
        Body& b=*shape.body;
        if (b.follow && !b.frozen) {
            b.follow(b.queryOwner);
            shape=shapeOf(b);
        }
    }
    if (!dynamicCount || shapes.size()<2) return;
    // For large fixed scenes with one moving actor, narrow the sweep to
    // intersecting world bounds before sorting. Keep the
    // simulation array intact for the next substep.
    if(dynamicCount==1 && shapes.size()>=64){
        candidates.clear();
        for(auto& other:shapes)if(&other!=dynamic && other.body->collision && !other.body->sensor &&
                allowed(*dynamic->body,*other.body) && overlaps(*dynamic,other))candidates.push_back(&other);
        auto left=[](Shape* s){return s->center[0]-s->extent[0];};
        std::stable_sort(candidates.begin(),candidates.end(),[&](Shape* a,Shape* b){return left(a)<left(b);});
        for(int i=0;i<8 && !candidates.empty();i++){
            bool changed=false;
            for(auto* other:candidates){
                Contact hit;
                if(contact(*dynamic,*other,hit))changed|=resolve(*dynamic,*other,hit);
            }
            if(!changed)break;
        }
        return;
    }
    // A lone dynamic body in open space needs one linear overlap scan.
    // If there is any candidate, retain the exact ordering of the solver.
    if (dynamicCount==1 && shapes.size()>=16) {
        auto candidate=[&](const Shape& s) {
            return &s!=dynamic && s.body->collision && !s.body->sensor && overlaps(*dynamic,s);
        };
        if (std::none_of(shapes.begin(),shapes.end(),candidate)) return;
    }
    auto left=[](const Shape& s){return s.center[0]-s.extent[0];};
    std::sort(shapes.begin(),shapes.end(),[&](const Shape& a,const Shape& b){return left(a)<left(b);});
    // Skip static-static runs without changing the order of contact resolution.
    nextDynamic.resize(shapes.size()+1);
    nextDynamic.back()=shapes.size();
    for (std::size_t i=shapes.size();i--;) {
        const auto& b=*shapes[i].body;
        nextDynamic[i]=b.solverMassInv() && b.collision && !b.sensor ? i : nextDynamic[i+1];
    }
    pairs.clear();
    for (std::size_t i=0;i<shapes.size();++i) {
        auto& a=shapes[i];
        if (!a.body->collision || a.body->sensor) continue;
        auto next=[&](std::size_t j) { return a.body->solverMassInv() ? j : nextDynamic[j]; };
        for (std::size_t j=next(i+1);j<shapes.size();j=next(j+1)) {
            auto& b=shapes[j];
            if (left(b)>a.center[0]+a.extent[0]+eps) break;
            if (!b.body->collision || b.body->sensor) continue;
            if (allowed(*a.body,*b.body) && overlaps(a,b)) pairs.emplace_back(i,j);
        }
    }
    for (int iteration=0;iteration<8 && !pairs.empty();++iteration) {
        bool changed=false;
        for (auto [i,j]:pairs) {
            Contact c;
            if (!contact(shapes[i],shapes[j],c)) continue;
            if (resolve(shapes[i],shapes[j],c)) changed=true;
        }
        if (!changed) break;
    }
}
} // namespace blue::physics
