#include "Animation.h"
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <limits>
#include <utility>

namespace blue::anim {
namespace {
template<class V> V checked(V v) {
    for (float x:v) if (!std::isfinite(x)) throw std::invalid_argument("Expected finite coordinates");
    return v;
}
Vec scaleChecked(Vec v) {
    for (float x:checked(v)) if (x<=0) throw std::invalid_argument("Scale must be positive");
    return v;
}
Quat unit(Quat q) {
    double n=0;
    for (float a:q) n+=double(a)*a;
    if (!std::isfinite(n) || n<1e-20) throw std::invalid_argument("Invalid rotation");
    for (auto& a:q) a/=std::sqrt(n);
    return q;
}
Quat multiply(Quat a,Quat b) {
    auto [x,y,z,w]=a;
    auto [i,j,k,s]=b;
    return unit({w*i+x*s+y*k-z*j,w*j+y*s+z*i-x*k,w*k+z*s+x*j-y*i,w*s-x*i-y*j-z*k});
}
Quat euler(Vec degrees) {
    Quat q{0,0,0,1};
    checked(degrees);
    for (int i=0;i<3;++i) {
        float a=degrees[i]*(3.14159265358979323846f/360);
        Quat r{0,0,0,std::cos(a)};
        r[i]=std::sin(a);
        q=multiply(r,q);
    }
    return q;
}
Vec mix(Vec a,Vec b,float f) {
    for (int i=0;i<3;++i) a[i]=(1-f)*a[i]+f*b[i];
    return a;
}
Quat mix(Quat a,Quat b,float f) {
    a=unit(a);
    b=unit(b);
    float d=0;
    for (int i=0;i<4;++i) d+=a[i]*b[i];
    if (d<0) { for (auto& x:b) x=-x; d=-d; }
    float l=1-f,r=f;
    if (d<0.9995f) {
        float theta=std::acos(d);
        l=std::sin(theta*l)/std::sin(theta);
        r=std::sin(theta*r)/std::sin(theta);
    }
    for (int i=0;i<4;++i) a[i]=a[i]*l+b[i]*r;
    return unit(a);
}
template<class T>
T sample(const std::vector<Key<T>>& keys,double t,T rest) {
    if (keys.empty()) return rest;
    if (t<=keys.front().time) return keys.front().value;
    if (t>=keys.back().time) return keys.back().value;
    auto next=std::upper_bound(keys.begin(),keys.end(),t,
        [](double value,const Key<T>& k){ return value<k.time; });
    const auto& prev=*(next-1);
    return mix(prev.value,next->value,float((t-prev.time)/(next->time-prev.time)));
}
Matrix matrix(const Pose& p) {
    auto [x,y,z,w]=unit(p.rotation);
    Matrix r{{{1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),p.pos[0]},
              {2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),p.pos[1]},
              {2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y),p.pos[2]}}};
    for (auto& row:r.m) for (int j=0;j<3;++j) row[j]*=p.scale[j];
    return r;
}
void validateRate(double rate) {
    if (!(std::isfinite(rate) && rate>0)) throw std::invalid_argument("Speed must be positive and finite");
}
Vec point(const MeshData& mesh,std::size_t i) {
    const auto* p=mesh.vertices.data()+i*MeshData::stride;
    return {p[0],p[1],p[2]};
}
}

Vec Matrix::transform(Vec v) const {
    Vec result;
    for (int i=0;i<3;++i)
        result[i]=m[i][0]*v[0]+m[i][1]*v[1]+m[i][2]*v[2]+m[i][3];
    return result;
}
Matrix Matrix::operator*(const Matrix& b) const {
    Matrix r;
    for (int i=0;i<3;++i) for (int j=0;j<4;++j)
        r.m[i][j]=m[i][0]*b.m[0][j]+m[i][1]*b.m[1][j]+m[i][2]*b.m[2][j]+(j==3?m[i][3]:0);
    return r;
}
Matrix Matrix::normalMatrix() const {
    Matrix r;
    for (int i=0;i<3;++i) for (int j=0;j<3;++j) {
        int a=(i+1)%3,b=(i+2)%3,c=(j+1)%3,d=(j+2)%3;
        r.m[i][j]=m[a][c]*m[b][d]-m[a][d]*m[b][c];
    }
    float det=0;
    for (int j=0;j<3;++j) det+=r.m[0][j]*m[0][j];
    for (auto& row:r.m) for (int j=0;j<3;++j) row[j]=det!=0 ? row[j]/det : 0;
    return r;
}
unsigned Rig::find(const std::string& name) const {
    auto i=names.find(name);
    if (i==names.end()) throw std::invalid_argument("TRE cannot find node '"+name+"'. Check model.nodes().");
    return i->second;
}
Player::Player(MeshData&& mesh,Rig&& skeleton)
    : rig(std::move(skeleton)),base(std::move(mesh)),pose(rig.nodes.size()),offset(pose.size()),
      world(pose.size()),palette(rig.joints.size()) {
    if (!rig.weights.empty()) {
        weights.resize(base.vertices.size()/MeshData::stride);
        for (auto& w:rig.weights) weights.at(w.vertex)+=w.weight;
        for (auto& w:rig.weights) w.weight/=weights[w.vertex];
    }
}
int Player::lookup(const std::string& name) const {
    for (std::size_t i=0;i<rig.clips.size();++i)
        if (rig.clips[i].name==name) return int(i);
    throw std::invalid_argument("TRE cannot find animation '"+name+"'. Check model.animations().");
}
double Player::duration(const std::string& name) const {
    int i=name.empty()?active:lookup(name);
    return i<0 ? 0 : rig.clips[i].seconds;
}
void Player::add(const std::string& name,const std::vector<Frame>& keys,const std::string& node) {
    if (name.empty() || keys.size()<2) throw std::invalid_argument("Supply a name and at least two keyframes");
    Track track{};
    track.node=rig.find(node);
    track.relative=true;
    const auto& rest=rig.nodes[track.node].rest;
    double last=-1;
    for (auto& k:keys) {
        if (!(std::isfinite(k.time) && k.time>=0 && k.time>last) || (last<0 && k.time!=0))
            throw std::invalid_argument("TRE model.addAnimation() needs keyframe times in seconds starting at zero and increasing at every frame.");
        if (!k.pos && !k.rotation && !k.scale) throw std::invalid_argument("Empty keyframe");
        if (k.pos) {
            Vec v=checked(*k.pos);
            for (int i=0;i<3;++i) v[i]+=rest.pos[i];
            track.positions.push_back({k.time,checked(v)});
        }
        if (k.rotation) track.rotations.push_back({k.time,multiply(rest.rotation,euler(*k.rotation))});
        if (k.scale) {
            Vec v=scaleChecked(*k.scale);
            for (int i=0;i<3;++i) v[i]*=rest.scale[i];
            track.scales.push_back({k.time,checked(v)});
        }
        last=k.time;
    }
    for (auto& clip:rig.clips) if (clip.name==name) {
        for (auto& t:clip.tracks) if (!t.relative || t.node==track.node)
            throw std::invalid_argument("Animation or node track already exists");
        clip.tracks.push_back(std::move(track));
        clip.seconds=std::max(clip.seconds,last);
        invalidate();
        return;
    }
    Clip clip{name,last,{}};
    clip.tracks.push_back(std::move(track));
    rig.clips.push_back(std::move(clip));
}
void Player::play(const std::string& name,bool loop,double rate,double blend,bool restart) {
    int id=lookup(name);
    validateRate(rate);
    if (!(std::isfinite(blend) && blend>=0)) throw std::invalid_argument("Invalid fade duration");
    if (id!=active || restart || (!playing && time>=duration(""))) {
        if (blend>0) { evaluate(); from=pose; }
        else from.clear();
        active=id;
        time=elapsed=0;
        fade=blend;
        invalidate();
    }
    speed=rate;
    looping=loop;
    playing=true;
}
void Player::resume() {
    if (active<0) throw std::invalid_argument("Select an animation first");
    if (!looping && time>=duration("")) return;
    playing=true;
}
void Player::stop() {
    active=-1;
    playing=false;
    time=fade=elapsed=0;
    from.clear();
    invalidate();
}
void Player::step(double dt) {
    if (!(std::isfinite(dt) && dt>=0 && std::isfinite(dt*speed+time)))
        throw std::invalid_argument("Invalid animation step");
    if (!playing || dt==0) return;
    double end=duration("");
    time+=dt*speed;
    elapsed+=dt;
    if (time>=end) {
        if (looping) time=std::fmod(time,end);
        else { time=end; playing=false; elapsed=fade; }
    }
    if (elapsed>=fade) from.clear();
    invalidate();
}
void Player::seek(double seconds) {
    if (active<0 || !(seconds>=0 && seconds<=duration("")))
        throw std::invalid_argument("Seek outside current animation");
    if (seconds==time && from.empty()) return;
    time=seconds;
    from.clear();
    invalidate();
}
void Player::setSpeed(double rate) { validateRate(rate); speed=rate; }
void Player::setNode(const std::string& node,Vec pos,Vec rotation,Vec scale) {
    offset[rig.find(node)]={checked(pos),euler(rotation),scaleChecked(scale)};
    invalidate();
}
void Player::resetNode(const std::string& node) {
    if (node.empty()) std::fill(offset.begin(),offset.end(),Pose{});
    else offset[rig.find(node)]={};
    invalidate();
}
void Player::setParent(const std::string& child,const std::string& parent) {
    unsigned id=rig.find(child),target=rig.find(parent);
    if (!id) throw std::invalid_argument("Cannot reparent @model");
    if (target==rig.nodes[id].parent) return;
    for (unsigned p=target;p;p=rig.nodes[p].parent)
        if (p==id) throw std::invalid_argument("A node cannot be its own ancestor");
    // Track and joint indices stay stable. Rebuild the traversal only when
    // the hierarchy changes. Parents must be evaluated before their children.
    std::size_t count=rig.nodes.size();
    std::vector<unsigned> first(count),next(count),visit;
    visit.reserve(count);
    for (unsigned i=1;i<count;++i) {
        unsigned p=i==id ? target : rig.nodes[i].parent;
        next[i]=first[p];
        first[p]=i;
    }
    visit.push_back(0);
    for (std::size_t i=0;i<visit.size();++i)
        for (unsigned n=first[visit[i]];n;n=next[n]) visit.push_back(n);
    if (originalParents.empty()) {
        originalParents.reserve(count);
        for (auto& n:rig.nodes) originalParents.push_back(n.parent);
    }
    order.swap(visit);
    rig.nodes[id].parent=target;
    invalidate();
}
void Player::resetHierarchy() {
    for (std::size_t i=0;i<originalParents.size();++i) rig.nodes[i].parent=originalParents[i];
    order.clear();
    originalParents.clear();
    invalidate();
}
void Player::evaluate() {
    if (!dirty) return;
    for (std::size_t i=0;i<pose.size();++i) pose[i]=rig.nodes[i].rest;
    if (active>=0) for (const auto& t:rig.clips[active].tracks) {
        auto& p=pose[t.node];
        p.pos=sample(t.positions,time,p.pos);
        p.rotation=sample(t.rotations,time,p.rotation);
        p.scale=sample(t.scales,time,p.scale);
    }
    for (std::size_t index=0;index<pose.size();++index) {
        auto i=order.empty()?index:order[index];
        const auto& node=rig.nodes[i];
        auto& p=pose[i];
        if (!from.empty()) {
            float f=float(elapsed/fade);
            p={mix(from[i].pos,p.pos,f),mix(from[i].rotation,p.rotation,f),mix(from[i].scale,p.scale,f)};
        }
        // Preserve the exact bind matrix (including shear) on untracked nodes.
        Matrix local=p.pos==node.rest.pos && p.rotation==node.rest.rotation && p.scale==node.rest.scale
            ? node.local : matrix(p);
        const auto& edit=offset[i];
        if (edit.pos!=Vec{} || edit.rotation!=Quat{0,0,0,1} || edit.scale!=Vec{1,1,1})
            local=local*matrix(edit);
        world[i]=i ? world[node.parent]*local : local;
    }
    dirty=false;
}
Vec Player::nodePosition(const std::string& name) {
    evaluate();
    return world[rig.find(name)].transform({});
}
// Deform once per changed pose. Both the shadow and camera passes consume the
// same vertex buffer. The bind mesh remains available for subsequent edits.
void Player::deform() {
    evaluate();
    const auto count=base.vertices.size()/MeshData::stride;
    if (output.vertices.size()!=base.vertices.size()) output.vertices=base.vertices;
    output.normals.resize(count);
    auto vertex=[&](std::size_t v,const Palette& transform,float w) {
        auto p=transform.point.transform(point(base,v));
        auto n=base.normals.empty()?Vec{}:transform.normal.transform(base.normals[v]);
        for (int k=0;k<3;++k) {
            output.vertices[v*MeshData::stride+k]+=w*p[k];
            output.normals[v][k]+=w*n[k];
        }
    };
    auto rigid=[&](std::size_t first,std::size_t length,const Matrix& m) {
        Palette transform{m,m.normalMatrix()};
        for (std::size_t v=first;v<first+length;++v) {
            auto* dst=output.vertices.data()+v*MeshData::stride;
            if (!weights.empty() && weights[v]) {
                std::fill_n(dst,3,0.f);
                output.normals[v]={};
            } else {
                // Rigid vertices have exactly one transform. Avoid clearing
                // and accumulating them through the weighted path.
                Vec p=transform.point.transform(point(base,v));
                std::copy(p.begin(),p.end(),dst);
                output.normals[v]=base.normals.empty()?Vec{}:transform.normal.transform(base.normals[v]);
            }
        }
    };
    if (rig.parts.empty()) rigid(0,count,world[0]);
    else for (auto& part:rig.parts)
        rigid(part.first,part.count,world[part.node]*part.inverseWorld);
    for (std::size_t i=0;i<palette.size();++i) {
        auto& bone=rig.joints[i];
        Matrix transform=world[bone.node]*bone.inverseBind;
        palette[i]={transform,transform.normalMatrix()};
    }
    for (auto& w:rig.weights) vertex(w.vertex,palette[w.joint],w.weight);
    for (auto& n:output.normals) {
        float norm=std::sqrt(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]);
        if (norm>1e-12f) for (float& x:n) x/=norm;
    }
    geometryDirty=false;
}
const MeshData& Player::result() {
    if (geometryDirty) deform();
    return output;
}
std::vector<Vec> Player::vertices(bool posed) {
    const auto& source=posed?result():base;
    std::vector<Vec> v(source.vertices.size()/MeshData::stride);
    for (std::size_t i=0;i<v.size();++i) v[i]=point(source,i);
    return v;
}
std::vector<Triangle> Player::triangles() const {
    std::vector<Triangle> t(base.indices.size()/3);
    for (std::size_t i=0;i<t.size();++i) std::copy_n(base.indices.data()+3*i,3,t[i].begin());
    return t;
}
void Player::edit() {
    deformationBase.reset();
    deformationCreatedBackup=false;
    if (!backup) backup=base;
    // The shader reconstructs geometric face normals for edited geometry.
    base.normals.clear();
    geometryDirty=upload=true;
}
void Player::setVertex(std::size_t i,Vec v) {
    if (i>=base.vertices.size()/MeshData::stride) throw std::out_of_range("Invalid vertex index");
    checked(v);
    edit();
    std::copy(v.begin(),v.end(),base.vertices.data()+i*MeshData::stride);
}
void Player::setVertices(const std::vector<Vec>& p) {
    if (p.size()!=base.vertices.size()/MeshData::stride)
        throw std::invalid_argument("Expected one position per vertex. Use setMesh to change topology");
    for (auto& v:p) checked(v);
    edit();
    for (std::size_t i=0;i<p.size();++i)
        std::copy(p[i].begin(),p[i].end(),base.vertices.data()+i*MeshData::stride);
}
void Player::setMesh(const std::vector<Vec>& p,const std::vector<Triangle>& t,
                     const std::optional<std::vector<UV>>& uv) {
    if (!rig.joints.empty() || rig.parts.size()>1)
        throw std::invalid_argument("Use setVertices to preserve skin weights and mesh parts");
    if (p.size()<3 || p.size()>16u*1024*1024 || t.empty() || t.size()>64u*1024*1024/3 ||
        (uv && uv->size()!=p.size())) throw std::invalid_argument("Invalid mesh size or UV count");
    MeshData next;
    next.vertices.reserve(p.size()*MeshData::stride);
    next.indices.reserve(t.size()*3);
    for (std::size_t i=0;i<p.size();++i) {
        auto [x,y,z]=checked(p[i]);
        auto [u,v]=uv?checked((*uv)[i]):UV{};
        next.vertices.insert(next.vertices.end(),{x,y,z,u,v});
    }
    for (auto& face:t) {
        if (face[0]==face[1] || face[1]==face[2] || face[0]==face[2])
            throw std::invalid_argument("A triangle requires three different indices");
        for (auto i:face) {
            if (i>=p.size()) throw std::out_of_range("Invalid triangle index");
            next.indices.push_back(i);
        }
    }
    deformationBase.reset();
    deformationCreatedBackup=false;
    if (!backup) backup=std::move(base);
    base=std::move(next);
    if (!rig.parts.empty()) rig.parts[0].count=unsigned(p.size());
    output.vertices.clear();
    topology=geometryDirty=upload=true;
}
void Player::resetMesh() {
    deformationBase.reset();
    deformationCreatedBackup=false;
    if (!backup) return;
    base=std::move(*backup);
    backup.reset();
    if (rig.parts.size()==1) rig.parts[0].count=unsigned(base.vertices.size()/MeshData::stride);
    output.vertices.clear();
    topology=geometryDirty=upload=true;
}

// Deform the local bind mesh, not the world transform. Axis a is the
// longitudinal axis; b,c are its cyclic right-handed transverse axes.
// The original normal stream is transformed by J^-T, preserving smoothing
// and UV seams. Missing/zero normals keep the existing geometric fallback.
void Player::applyDeformation(DeformMode mode,double amount,int axis,double frequency,double phase) {
    if(!rig.joints.empty() || !rig.clips.empty())
        throw std::invalid_argument("TRE deformation requires a static non-skinned mesh.");
    if(axis<0 || axis>2 || !std::isfinite(amount) || std::abs(amount)>1e6 ||
       !std::isfinite(frequency) || frequency<0 || frequency>1e6 || !std::isfinite(phase))
        throw std::invalid_argument("TRE deformation requires a finite axis, amount in +/-1e6, frequency in 0..1e6 and phase.");
    const auto& source=deformationBase ? *deformationBase : base;
    const std::size_t count=source.vertices.size()/MeshData::stride;
    if(!count || count>1024u*1024u || source.indices.size()>6u*1024u*1024u ||
       source.vertices.size()%MeshData::stride ||
       (!source.normals.empty() && source.normals.size()!=count))
        throw std::invalid_argument("TRE deformation supports up to 1M vertices and 2M triangles.");
    auto positions=source.vertices;
    auto normals=source.normals;
    constexpr double radians=3.14159265358979323846/180.;
    const int a=axis,b=(axis+1)%3,c=(axis+2)%3;
    const double waveRate=frequency*2*3.14159265358979323846;
    const double phaseRadians=std::remainder(phase,360.)*radians;
    const double k=amount*radians;
    auto checkedFloat=[](double v){
        if(!std::isfinite(v) || std::abs(v)>std::numeric_limits<float>::max())
            throw std::invalid_argument("TRE deformation result exceeds finite vertex range.");
        return float(v);
    };
    // Validate into independent streams. A bad operation must leave an
    // existing deformation, its baseline and its collision bounds untouched.
    for(std::size_t i=0;i<count;++i){
        auto* p=positions.data()+i*MeshData::stride;
        double t=p[a],u=p[b],v=p[c];
        double na=normals.empty()?0:normals[i][a];
        double nb=normals.empty()?0:normals[i][b];
        double nc=normals.empty()?0:normals[i][c];
        double theta=mode==DeformMode::Wave ? waveRate*t+phaseRadians : k*t;
        if(!std::isfinite(theta) || std::abs(theta)>1e9)
            throw std::invalid_argument("TRE deformation angular argument exceeds 1e9 radians.");
        double cs=std::cos(theta),sn=std::sin(theta);
        if(mode==DeformMode::Wave){
            p[b]=checkedFloat(u+amount*sn);
            na-=amount*waveRate*cs*nb;
        }else if(mode==DeformMode::Twist){
            const double ub=cs*u-sn*v,vc=sn*u+cs*v;
            p[b]=checkedFloat(ub);p[c]=checkedFloat(vc);
            const double nbb=cs*nb-sn*nc,ncc=sn*nb+cs*nc;
            na+=k*(vc*nbb-ub*ncc);nb=nbb;nc=ncc;
        }else if(mode==DeformMode::Bend){
            const double radial=1+k*u;
            if(!std::isfinite(radial) || radial<=1e-6)
                throw std::invalid_argument("TRE bend folds or collapses the transverse axis; reduce curvature.");
            // Stable small-curvature form, avoiding subtraction of huge radii
            // and overflow in 1/k. At k=0 this is exactly identity.
            if(theta!=0){
                p[a]=checkedFloat(t*(sn/theta)+u*sn);
                const double half=std::sin(theta*.5);
                p[b]=checkedFloat(u*cs-t*(2*half*half/theta));
            }
            const double axial=na/radial;
            na=cs*axial+sn*nb;
            nb=-sn*axial+cs*nb;
        }else throw std::invalid_argument("TRE unknown deformation mode.");
        if(!normals.empty()){
            const double length=std::hypot(na,nb,nc);
            if(!std::isfinite(length))throw std::invalid_argument("TRE invalid deformation normal.");
            if(length>0)normals[i][a]=float(na/length),normals[i][b]=float(nb/length),normals[i][c]=float(nc/length);
        }
    }
    if(!deformationBase){
        // Allocate both snapshots before mutating state. The pre-effect
        // baseline can include manual edits; backup retains the loaded mesh.
        MeshData baseline=base;
        if(!backup){
            MeshData original=base;
            backup=std::move(original);
            deformationCreatedBackup=true;
        }
        deformationBase=std::move(baseline);
    }
    base.vertices=std::move(positions);
    base.normals=std::move(normals);
    geometryDirty=upload=true;
}
bool Player::resetDeformation() {
    if(!deformationBase)return false;
    base=std::move(*deformationBase);
    deformationBase.reset();
    if(deformationCreatedBackup)backup.reset();
    deformationCreatedBackup=false;
    geometryDirty=upload=true;
    return true;
}
} // namespace blue::anim
