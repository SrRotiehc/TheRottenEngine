#pragma once
// Stored copies share the same mesh/material until a member is edited.
// Ordinary renderInstances() never allocates a group or physics bodies.
struct ModelGroup:std::enable_shared_from_this<ModelGroup> {
    using Item=std::shared_ptr<Model>;
    std::vector<Item> items;
    std::vector<Item> pool;
    Item seed;
    std::function<void(Model&)> configure;
    bool suspended=false;
    uint32_t layer=1,mask=~0u;
    std::weak_ptr<ModelGroup> against;
    void reserve(int n){
        if(!seed || n<0)throw py::value_error("Use model.group() and a nonnegative capacity.");
        items.reserve(n);
        while(pool.size()+items.size()<size_t(n))pool.push_back(std::make_shared<Model>());
    }
    Item spawn(phys::Vec pos){
        if(!seed)throw py::value_error("Use model.group() to create a spawnable group.");
        requireCopySource(*seed);
        finiteValues(pos,"spawn");
        auto copy=seed->data;
        copy.pos=pos;
        Item free;
        if(!pool.empty() && !seed->player && pool.back().use_count()==1){
            free=std::move(pool.back());
            pool.pop_back();
        }
        auto p=copyModel(*seed,copy,std::move(free));
        if(configure)configure(*p);
        if(p->body){
            p->body->layer=layer;
            p->body->mask=mask;
            p->body->frozen=suspended;
        }
        p->owner=shared_from_this();
        items.push_back(p);
        return p;
    }
    void recycle(Item& p){
        p->owner.reset();
        p->unload();
        if(seed && !seed->player && p.use_count()==1){
            pool.push_back(std::move(p));
        }
    }
    void clear(){
        for(auto& p:items)recycle(p);
        items.clear();
    }
    void suspend(bool on){
        suspended=on;
        for(auto& p:items)if(p->body)p->body->frozen=on;
    }
    phys::Vec speed{};
    bool local=false;
    std::weak_ptr<Model> target;

    size_t index(int i) const {
        auto n=static_cast<long long>(items.size());
        auto j=i<0?n+i:i;
        if (j<0 || j>=n) throw py::index_error("TRE ModelGroup index out of range.");
        return static_cast<size_t>(j);
    }
    void remove(int i) {
        auto j=index(i);
        recycle(items[j]);
        items.erase(items.begin()+j);
    }
    void unload() {
        for (auto& p:items) { p->owner.reset(); p->unload(); }
        items.clear();
        pool.clear(); seed.reset(); configure={}; against.reset();
        speed={};
        target.reset();
    }
    void addPhysics(const std::string& kind,const std::string& collider,double mass,bool gravity,
                    double friction,double restitution,bool sensor,
                    const std::optional<phys::Vec>& size,const std::optional<phys::Vec>& offset) {
        auto init=[=](Model& p){p.addPhysics(kind,collider,mass,gravity,friction,restitution,sensor,size,offset);};
        if(seed && items.empty()){init(*seed);seed->removePhysics();}
        size_t done=0;
        try {
            for (auto& p:items) {
                init(*p);
                p->body->layer=layer;
                p->body->mask=mask;
                p->body->frozen=suspended;
                ++done;
            }
            configure=init;
        } catch (...) {
            while (done) items[--done]->removePhysics();
            throw;
        }
    }
    void translate(phys::Vec v,bool relative,double dt) {
        for (double& x:v) x*=dt;
        finiteValues(v,"ModelGroup.move()");
        for (auto& p:items) {
            auto delta=relative?p->data.toWorld(v):v;
            auto pos=p->data.pos;
            for (int k=0;k<3;++k) pos[k]+=delta[k];
            p->poseChanged(); p->data.pos=finiteValues(pos,"ModelGroup.move()");
        }
    }
    static bool touching(Model& p,Model& other) {
        p.follow();
        return p.physics().touches(other.physics());
    }
    bool collides(Model& other) const {
        other.follow();
        for (auto& p:items) if (touching(*p,other)) return true;
        return false;
    }
    std::vector<size_t> hits(Model& other) const {
        other.follow();
        std::vector<size_t> out;
        for (size_t i=0;i<items.size();++i) if (touching(*items[i],other)) out.push_back(i);
        return out;
    }
    // Evaluate all rules against the same post-movement membership.
    // Keep the scratch capacity between frames for large projectile pools.
    std::vector<size_t> removals;
    void collectRemovals() {
        removals.clear();
        auto enemy=against.lock();
        auto other=target.lock();
        if (other && other->body) other->follow();
        else other.reset();
        if(!enemy && !other)return;
        for(size_t i=0;i<items.size();++i){
            auto& p=items[i];
            if(!p->body)continue;
            if(other && touching(*p,*other)){removals.push_back(i);continue;}
            if(enemy){
                p->follow();
                for(auto& candidate:enemy->items)if(candidate->body && touching(*candidate,*p)){
                    removals.push_back(i);
                    break;
                }
            }
        }
    }
    void applyRemovals(){
        if(removals.empty())return;
        size_t next=0,write=removals.front();
        for(size_t read=write;read<items.size();++read){
            if(next<removals.size() && removals[next]==read){
                recycle(items[read]);
                ++next;
            }else items[write++]=std::move(items[read]);
        }
        items.resize(write);
        removals.clear();
    }
    void render() {
        requireGL();
        for (auto& p:items) {
            p->refresh();
            p->syncPose();
            if (prepareView(p->data)) DrawBasis(p->data).submit(p->data,p->binding.get());
        }
        if (!lighting.enabled && !rayImage::active() && !items.empty() && !items.front()->data.ordered) flushScene();
    }
};

// Weak ownership keeps rules from extending a group's lifetime.
std::vector<std::weak_ptr<ModelGroup>> rules;
void setGroupRule(ModelGroup& self,phys::Vec move,
                  Model* other,bool local,std::weak_ptr<ModelGroup> against) {
    auto group=self.shared_from_this();
    finiteValues(move,"ModelGroup.rule()");
    if (other) {
        other->physics();
        for (auto& p:group->items) {
            p->physics();
            if (p.get()==other) throw py::value_error("TRE removeOn must be outside this group.");
        }
    }
    group->speed=move;
    group->local=local;
    group->against=against;
    group->target.reset();
    if (other) group->target=other->shared_from_this();
    rules.erase(std::remove_if(rules.begin(),rules.end(),[&](auto& w){
        auto existing=w.lock();
        return !existing || existing==group;
    }),rules.end());
    if (other || move!=phys::Vec{} || !group->against.expired()) rules.push_back(group);
}
void groupRule(ModelGroup& self,phys::Vec move,Model* other,bool local) {
    setGroupRule(self,move,other,local,{});
}
void tickGroups(double dt) {
    if(!dt || rules.empty())return;
    rules.erase(std::remove_if(rules.begin(),rules.end(),[](auto& w){return w.expired();}),rules.end());
    for(auto& w:rules)if(auto g=w.lock();g && !g->suspended && g->speed!=phys::Vec{})
        g->translate(g->speed,g->local,dt);
    for(auto& w:rules)if(auto g=w.lock();g && !g->suspended)g->collectRemovals();
    for(auto& w:rules)if(auto g=w.lock();g && !g->suspended)g->applyRemovals();
}

void removeModel(Model& self){
    if(auto group=self.owner.lock()){
        auto index=std::find_if(group->items.begin(),group->items.end(),[&](auto& p){return p.get()==&self;});
        if(index!=group->items.end()){group->remove(int(index-group->items.begin()));return;}
    }
    self.unload();
}
void unloadForQuit(Model& model){
    if(auto group=model.owner.lock())group->unload();
    else model.unload();
}

using Triples=std::vector<phys::Vec>;
using Angles=std::optional<Triples>;
using Tints=std::optional<std::vector<Color>>;
void validateInstances(const Triples& positions,const Angles& rotations,const Angles& scales,const Tints& colors) {
    if ((rotations && rotations->size()!=positions.size()) ||
        (scales && scales->size()!=positions.size()) ||
        (colors && colors->size()!=positions.size()))
        throw py::value_error("TRE renderInstances() needs one rotation, scale or color per position. Omit lists that should use the model defaults.");
    for (size_t i=0;i<positions.size();++i) {
        for (auto v:positions[i]) if (!std::isfinite(v))
            throw py::value_error(("TRE renderInstances().positions["+std::to_string(i)+"] must contain three finite coordinates.").c_str());
        if (colors) checkColor((*colors)[i]);
        if (rotations) for (auto v:(*rotations)[i]) checkAngle(v,"rotation");
        if (scales) for (auto v:(*scales)[i]) if (!validScale(float(v)))
            throw py::value_error(("TRE renderInstances().scales["+std::to_string(i)+"] needs three finite, positive scale factors.").c_str());
    }
}
void instancePose(Model_set& copy,size_t i,const Triples& positions,const Angles& rotations,
                  const Angles& scales,const Tints& colors) {
    copy.pos=positions[i];
    if (colors) copy.color=(*colors)[i];
    if (rotations) for (int k=0;k<3;++k) copy.rot[k]=float((*rotations)[i][k]);
    if (scales) for (int k=0;k<3;++k) copy.scale[k]=float((*scales)[i][k]);
}
std::shared_ptr<ModelGroup> makeInstances(Model& m,const Triples& positions,const Angles& rotations,
                                          const Angles& scales,const Tints& colors,bool collision) {
    requireCopySource(m);
    validateInstances(positions,rotations,scales,colors);
    auto g=std::make_shared<ModelGroup>();
    g->items.reserve(positions.size());
    auto copy=m.data;
    for (size_t i=0;i<positions.size();++i) {
        instancePose(copy,i,positions,rotations,scales,colors);
        g->items.push_back(copyModel(m,copy));
        g->items.back()->owner=g;
    }
    if (collision) g->addPhysics("static","auto",1,false,.5,0,false,{},{});
    return g;
}

void bindGroups(py::module_& m) {
    py::class_<ModelGroup>(m,"ModelGroup")
        .def("reserve",&ModelGroup::reserve,py::arg("count"))
        .def("spawn",&ModelGroup::spawn,py::arg("pos"))
        .def("activeCount",[](ModelGroup& g){return g.items.size();})
        .def("pause",[](ModelGroup& g){g.suspend(true);})
        .def("resume",[](ModelGroup& g){g.suspend(false);})
        .def("clear",&ModelGroup::clear)
        .def("collisionLayer",[](ModelGroup& g,uint32_t bits){g.layer=bits;for(auto& p:g.items)p->physics().layer=bits;},py::arg("bits"))
        .def("collisionMask",[](ModelGroup& g,uint32_t bits){g.mask=bits;for(auto& p:g.items)p->physics().mask=bits;},py::arg("bits"))
        .def("removeOnCollision",[](ModelGroup& g,ModelGroup& other){
            if(&g==&other)throw py::value_error("Expected a different group.");
            setGroupRule(g,g.speed,g.target.lock().get(),g.local,other.shared_from_this());
        },py::arg("other"))
        .def("hits",[](ModelGroup& g,ModelGroup& other){
            Members out;
            for(auto& p:other.items) if(g.collides(*p))out.push_back(p);
            return out;
        },py::arg("other"))
        .def("remove",[](ModelGroup& g,Model& obj){
            auto it=std::find_if(g.items.begin(),g.items.end(),[&](auto& p){return p.get()==&obj;});
            if(it==g.items.end())return false;
            g.remove(int(it-g.items.begin()));
            return true;
        },py::arg("model"))
        .def("__len__",[](const ModelGroup& g){return g.items.size();})
        .def("__getitem__",[](const ModelGroup& g,int i){return g.items[g.index(i)];})
        .def("addPhysics",&ModelGroup::addPhysics,
             py::arg("body")="static",py::arg("collider")="auto",py::arg("mass")=1.,
             py::arg("gravity")=true,py::arg("friction")=.5,py::arg("restitution")=0.,
             py::arg("sensor")=false,py::arg("size")=py::none(),py::arg("offset")=py::none())
        .def("removePhysics",[](ModelGroup& g){for(auto& p:g.items) p->removePhysics(); g.target.reset();g.configure={};g.against.reset();})
        .def("collidesWith",&ModelGroup::collides,py::arg("other"))
        .def("hits",&ModelGroup::hits,py::arg("other"))
        .def("move",[](ModelGroup& g,double x,double y,double z,bool local,bool perSecond){
            g.translate({x,y,z},local,perSecond?frame.delta:1.);
        },py::arg("x")=0.,py::arg("y")=0.,py::arg("z")=0.,py::kw_only(),
          py::arg("local")=true,py::arg("perSecond")=false)
        .def("rotate",[](ModelGroup& g,double x,double y,double z){
            for(auto& p:g.items) p->orient(x,y,z,true);
        },py::arg("x")=0.,py::arg("y")=0.,py::arg("z")=0.)
        .def("color",[](ModelGroup& g,Color rgb){
            auto c=checkColor(rgb);
            for(auto& p:g.items) p->data.color=c;
        },py::arg("color"))
        .def("rule",&groupRule,py::kw_only(),py::arg("move")=phys::Vec{},
             py::arg("removeOn").none()=py::none(),py::arg("local")=false)
        .def("remove",&ModelGroup::remove,py::arg("index"))
        .def("render",&ModelGroup::render)
        .def("unload",&ModelGroup::unload);
}
