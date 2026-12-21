#pragma once
// Stored copies share the same mesh/material until a member is edited.
// Ordinary renderInstances() never allocates a group or physics bodies.
struct ModelGroup:std::enable_shared_from_this<ModelGroup> {
    using Item=std::shared_ptr<Model>;
    std::vector<Item> items;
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
        items[j]->unload();
        items.erase(items.begin()+j);
    }
    void unload() {
        for (auto& p:items) p->unload();
        items.clear();
        speed={};
        target.reset();
    }
    void addPhysics(const std::string& kind,const std::string& collider,double mass,bool gravity,
                    double friction,double restitution,bool sensor,
                    const std::optional<phys::Vec>& size,const std::optional<phys::Vec>& offset) {
        size_t done=0;
        try {
            for (auto& p:items) {
                p->addPhysics(kind,collider,mass,gravity,friction,restitution,sensor,size,offset);
                ++done;
            }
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
            p->data.pos=finiteValues(pos,"ModelGroup.move()");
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
    void tick(double dt) {
        auto other=target.lock();
        if (other && other->body) other->follow();
        else other.reset();
        if (speed!=phys::Vec{}) translate(speed,local,dt);
        items.erase(std::remove_if(items.begin(),items.end(),[&](const Item& p){
            if (!p->data.mesh) return true;
            if (!other || !p->body || !touching(*p,*other)) return false;
            p->unload();
            return true;
        }),items.end());
    }
    void render() {
        requireGL();
        for (auto& p:items) {
            p->refresh();
            p->syncPose();
            if (prepareView(p->data)) DrawBasis(p->data).submit(p->data,p->binding.get());
        }
        if (!lighting.enabled) flushScene();
    }
};

// Weak ownership keeps rules from extending a group's lifetime.
std::vector<std::weak_ptr<ModelGroup>> rules;
void groupRule(ModelGroup& self,phys::Vec move,
               Model* other,bool local) {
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
    group->target.reset();
    if (other) group->target=other->shared_from_this();
    rules.erase(std::remove_if(rules.begin(),rules.end(),[&](auto& w){
        auto existing=w.lock();
        return !existing || existing==group;
    }),rules.end());
    if (other || move!=phys::Vec{}) rules.push_back(group);
}
void tickGroups(double dt) {
    rules.erase(std::remove_if(rules.begin(),rules.end(),[&](auto& w){
        auto g=w.lock();
        if (!g || g->items.empty()) return true;
        g->tick(dt);
        return g->items.empty();
    }),rules.end());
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
    }
    if (collision) g->addPhysics("static","auto",1,false,.5,0,false,{},{});
    return g;
}

void bindGroups(py::module_& m) {
    py::class_<ModelGroup>(m,"ModelGroup")
        .def("__len__",[](const ModelGroup& g){return g.items.size();})
        .def("__getitem__",[](const ModelGroup& g,int i){return g.items[g.index(i)];})
        .def("addPhysics",&ModelGroup::addPhysics,
             py::arg("body")="static",py::arg("collider")="auto",py::arg("mass")=1.,
             py::arg("gravity")=true,py::arg("friction")=.5,py::arg("restitution")=0.,
             py::arg("sensor")=false,py::arg("size")=py::none(),py::arg("offset")=py::none())
        .def("removePhysics",[](ModelGroup& g){for(auto& p:g.items) p->removePhysics(); g.target.reset();})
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
