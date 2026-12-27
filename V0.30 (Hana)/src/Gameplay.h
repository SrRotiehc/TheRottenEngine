#pragma once

using Members=std::vector<std::shared_ptr<Model>>;
using V3=phys::Vec;
static Members nearby(V3 center,V3 size,bool sphere,uint32_t mask) {
    syncLinkedBodies();
    phys::Transform t;
    t.pos=finiteValues(center,"overlap");
    for(double x:size) if(!(x>0 && std::isfinite(x))) throw py::value_error("Expected positive dimensions.");
    phys::Body probe(t,{{},size},phys::Type::Static,sphere,1,false,0,0,true);
    probe.mask=mask;
    Members hits;
    for(auto& w:g_models) if(auto m=w.lock();m && m->body && probe.touches(*m->body,true)) hits.push_back(m);
    return hits;
}

static V3 unitVector(V3 v,double distance) {
    double n=std::hypot(v[0],v[1],v[2]);
    if(!(n>0 && std::isfinite(n) && distance>0 && std::isfinite(distance)))
        throw py::value_error("Expected nonzero direction and positive distance.");
    for(auto& x:v)x/=n;
    return v;
}
// Share result conversion so a batch returns exactly the individual query
// representation, including Python model identity and hit-point arithmetic.
static std::shared_ptr<Model> rayModel(const phys::RayResult& result){
    return result.first?static_cast<Model*>(result.first->queryOwner)->shared_from_this():nullptr;
}
static py::object rayResult(const std::shared_ptr<Model>& hit,double distance,V3 origin,const V3& direction){
    if(!hit)return py::none();
    for(int i=0;i<3;i++)origin[i]+=distance*direction[i];
    return py::make_tuple(hit,distance,vectorTuple(origin));
}
static py::list raycastBatch(py::handle rays,std::uint32_t mask){
    if(!py::isinstance<py::sequence>(rays) || py::isinstance<py::str>(rays) ||
       py::isinstance<py::bytes>(rays))
        throw py::type_error("TRE raycastBatch() expects a finite sequence of ray tuples.");
    const auto sequence=py::borrow<py::sequence>(rays);
    const auto count=py::len(sequence);
    if(count>phys::maxRayBatch)throw py::value_error("TRE raycastBatch() supports at most 65536 rays per call.");
    std::vector<phys::RayQuery> queries;
    queries.reserve(count);
    // Read and validate all Python values before any world access. A custom
    // sequence may execute Python on indexing/conversion, so do not retain
    // native Body pointers or start the snapshot until conversion is done.
    for(std::size_t i=0;i<count;++i){
        py::object item=sequence[i];
        if(!py::isinstance<py::sequence>(item) || py::isinstance<py::str>(item) ||
           py::isinstance<py::bytes>(item))
            throw py::type_error("TRE raycastBatch() each ray must be (origin, direction, distance[, mask]).");
        auto spec=py::borrow<py::sequence>(item);
        auto fields=py::len(spec);
        if(fields!=3 && fields!=4)
            throw py::value_error("TRE raycastBatch() each ray must contain 3 or 4 values.");
        auto origin=argument<V3>(spec[0],"raycastBatch().origin","three coordinates");
        auto direction=argument<V3>(spec[1],"raycastBatch().direction","three coordinates");
        auto distance=argument<double>(spec[2],"raycastBatch().distance","a positive number");
        auto filter=fields==4?argument<std::uint32_t>(spec[3],"raycastBatch().mask","a 32-bit unsigned integer"):mask;
        finiteValues(origin,"raycastBatch");
        queries.push_back({origin,unitVector(direction,distance),distance,filter});
    }
    py::list output;
    if(queries.empty())return output;
    syncLinkedBodies();
    auto results=physicsWorld.raycastBatch(queries);
    // Freeze the hit owners before allocating any Python result objects:
    // allocation can trigger garbage collection/finalizers which may unload
    // a body. No raw Body* from results is dereferenced after this point.
    std::vector<std::shared_ptr<Model>> owners;
    owners.reserve(results.size());
    for(const auto& result:results)owners.push_back(rayModel(result));
    for(std::size_t i=0;i<queries.size();++i)
        output.append(rayResult(owners[i],results[i].second,queries[i].origin,queries[i].direction));
    return output;
}
static void bindQueries(py::module_& m) {
    m.def("overlapSphere",[](V3 p,double r,uint32_t mask){return nearby(p,{2*r,2*r,2*r},true,mask);},
        py::arg("position"),py::arg("radius"),py::arg("mask")=~0u);
    m.def("overlapBox",[](V3 p,V3 s,uint32_t mask){return nearby(p,s,false,mask);},
        py::arg("position"),py::arg("size"),py::arg("mask")=~0u);
    m.def("raycast",[](V3 origin,V3 direction,double distance,uint32_t mask)->py::object{
        syncLinkedBodies();
        auto v=unitVector(direction,distance);
        finiteValues(origin,"raycast");
        auto result=physicsWorld.raycast(origin,v,distance,mask);
        return rayResult(rayModel(result),result.second,origin,v);
    },py::arg("origin"),py::arg("direction"),py::arg("distance"),py::arg("mask")=~0u);
    m.def("raycastBatch",&raycastBatch,py::arg("rays"),py::arg("mask")=~0u,
        "Query up to 65536 rays in one world snapshot. Each ray is (origin, direction, distance[, mask]); results match raycast().");
    // HUD colliders use render-pixel XY coordinates independently of the
    // 3D world. Reuse the same exact shape intersection as the 3D query.
    m.def("raycast2D",[](blue::Pixel origin,blue::Pixel direction,double distance,uint32_t mask)->py::object{
        requireGL();
        auto point=hudPhysics::vec(hudPixels(origin));
        auto v=unitVector(hudPhysics::vec(direction),distance);
        std::shared_ptr<Hud> hit;
        for(auto& w:g_huds) if(auto p=w.lock();p && p->sprite && p->sprite->body.collision &&
                               (mask&p->sprite->body.layer)){
            p->sprite->sync();
            ++phys::collisionChecks;
            double d=phys::rayHit(phys::Shape(p->sprite->body),point,v,distance);
            if(d>=0 && (!hit || d<distance)){ hit=p; distance=d; }
        }
        if(!hit)return py::none();
        for(int i=0;i<2;i++)point[i]+=distance*v[i];
        return py::make_tuple(hit,distance,hudPhysics::pair(point));
    },py::arg("origin"),py::arg("direction"),py::arg("distance"),py::arg("mask")=~0u);
    m.def("overlapCone",[](V3 origin,V3 direction,double angle,double distance,uint32_t mask){
        syncLinkedBodies();
        auto v=unitVector(direction,distance);
        finiteValues(origin,"overlapCone");
        if(!(angle>0 && angle<90))throw py::value_error("Half-angle must be between 0 and 90 degrees.");
        Members hits;
        for(auto& w:g_models) if(auto p=w.lock();p && p->body && p->body->collision && (mask&p->body->layer)){
            ++phys::collisionChecks;
            if(phys::coneHit(phys::Shape(*p->body),origin,v,angle,distance))hits.push_back(p);
        }
        return hits;
    },py::arg("position"),py::arg("direction"),py::arg("angle"),py::arg("distance"),py::arg("mask")=~0u);
}

// A listener pays for contact tracking only once it has polled an event.
struct ContactLog {
    std::weak_ptr<Model> owner;
    struct Contact { std::weak_ptr<Model> model; std::uint64_t generation; };
    std::vector<Contact> contacts;
    std::array<std::vector<Contact>,3> changes;
    void sample(Model& model) {
        for(auto& list:changes)list.clear();
        std::vector<Contact> now;
        for(auto& w:g_models) if(auto p=w.lock();p && p->body && model.physics().touches(*p->body)){
            auto it=std::find_if(contacts.begin(),contacts.end(),[&](auto& old){return old.generation==p->bodyGeneration && old.model.lock()==p;});
            Contact current{p,p->bodyGeneration};
            changes[it==contacts.end()?0:1].push_back(current);
            now.push_back(current);
            if(it!=contacts.end())contacts.erase(it);
        }
        changes[2]=std::move(contacts);
        contacts=std::move(now);
    }
};
std::unordered_map<Model*,ContactLog> listeners;
void forgetContacts(Model* model){ listeners.erase(model); }
void sampleContacts(){
    if(!listeners.empty())syncLinkedBodies();
    for(auto it=listeners.begin();it!=listeners.end();){
        if(auto p=it->second.owner.lock();p && p->body){
            it->second.sample(*p);
            ++it;
        } else it=listeners.erase(it);
    }
}
void bindGameplay(py::class_<Model>& cls){
    const char* names[]={"onCollisionEnter","onCollisionStay","onCollisionExit"};
    for(int k=0;k<3;k++)cls.def(names[k],[k](Model& self){
        self.physics();
        auto& log=listeners[&self];
        if(log.owner.expired()){
            syncLinkedBodies();
            log={};
            log.owner=self.shared_from_this();
            log.sample(self);
        }
        Members out;
        for(auto& event:log.changes[k])if(auto p=event.model.lock()){
            if(k==2 || (p->body && event.generation==p->bodyGeneration))out.push_back(p);
        }
        log.changes[k].clear();
        return out;
    });
    cls.def("collisionLayer",[](Model& self,uint32_t layer){self.physics().layer=layer;},py::arg("bits"))
       .def("collisionMask",[](Model& self,uint32_t mask){self.physics().mask=mask;},py::arg("bits"))
       .def("characterController",[](Model& self,double accel,double brake,double slope,double step){
           auto& b=self.physics();
           if(!b.capsule || !b.inverseMass || b.sensor)
               throw py::value_error("Use a dynamic, solid capsule for the controller.");
           if(!(accel>0 && brake>0 && slope>=0 && slope<90 && step>=0 && std::isfinite(accel+brake+step)))
               throw py::value_error("Expected positive acceleration/deceleration, slope 0..89 and nonnegative step.");
           b.lockRotation(true);
           b.friction=0;
           b.slopeCos=std::cos(slope*pi_val/180);
           b.controller=true;
           b.standing=b.local.size[1];
           b.rise=step;
           b.accel=accel;
           b.brake=brake;
       },py::arg("acceleration")=40.,py::arg("deceleration")=50.,py::arg("slopeLimit")=45.,py::arg("stepHeight")=.25)
       .def("walk",[](Model& self,double x,double z,double speed){
           auto& b=self.physics();
           if(!b.controller || !std::isfinite(std::hypot(x,z)) || !(speed>=0 && std::isfinite(speed)))
               throw py::value_error("Enable characterController and use a finite direction and positive speed.");
           double factor=speed/std::max(1.,std::hypot(x,z));
           b.wish={factor*x,0,factor*z};
       },py::arg("x"),py::arg("z"),py::arg("speed")=4.)
       .def("jump",[](Model& self,double v){
           auto& b=self.physics();
           if(!(v>0 && std::isfinite(v))) throw py::value_error("Expected a positive jump speed.");
           if(!b.controller || paused || timeScale==0 || !physicsWorld.grounded(b))return false;
           b.velocity[1]=v;
           return true;
       },py::arg("speed")=3.)
       .def("crouch",[](Model& self,bool on,double factor){
           auto& b=self.physics();
           if(!b.controller || !(factor>0 && factor<=1))throw py::value_error("Enable the controller and use a factor in (0,1].");
           double diameter=std::max(b.local.size[0]*self.data.scale[0],b.local.size[2]*self.data.scale[2])/self.data.scale[1];
           return physicsWorld.resizeCharacter(b,on?std::max(diameter,b.standing*factor):b.standing);
       },py::arg("on")=true,py::arg("factor")=.6);
}
