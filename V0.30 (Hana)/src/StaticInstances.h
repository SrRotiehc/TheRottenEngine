#pragma once
#include <map>
// A cell owns a persistent local-space matrix stream. The camera and
// light passes use the same buffer, even across floating-origin shifts.
struct StaticInstances {
    using Key=std::array<double,3>;
    struct Entry:phys::Transform { Color tint; };
    struct Cell {
        std::vector<size_t> ids;
        std::shared_ptr<metrics::Stream> stream;
        std::shared_ptr<metrics::Occlusion> visibility;
    };
    std::shared_ptr<Model> base;
    std::map<Key,Cell> cells;
    std::vector<Entry> entries;
    uint64_t meshRevision=0;
    double width=16;
    V3 origin{};
    Key key(V3 p) const {
        for(int i=0;i<3;i++)p[i]=std::floor((p[i]+origin[i])/width);
        return p;
    }
    void set(size_t index,V3 pos,std::optional<V3> rotation,std::optional<V3> scale,std::optional<Color> color){
        if(index>=entries.size())throw py::index_error("TRE invalid static instance index");
        Entry next=entries[index];
        next.pos=finiteValues(pos);
        if(rotation)for(int i=0;i<3;i++)next.rot[i]=float(checkAngle((*rotation)[i],"rotation"));
        if(scale)for(int i=0;i<3;i++){
            float s=float((*scale)[i]);
            if(!validScale(s))throw py::value_error("Invalid instance scale");
            next.scale[i]=s;
        }
        if(color)next.tint=checkColor(*color);
        Key old=key(entries[index].pos),k=key(pos);
        if(k!=old){
            auto& cell=cells.at(old);
            auto& ids=cell.ids;
            ids.erase(std::find(ids.begin(),ids.end(),index));
            cell.stream.reset();
            if(ids.empty())cells.erase(old);
            cells[k].ids.push_back(index);
        }
        cells[k].stream.reset();
        entries[index]=next;
    }
    void upload(Cell& cell,V3 center){
        auto stream=std::make_shared<metrics::Stream>();
        V3 half{};
        instanceData.clear();
        for(size_t i:cell.ids){
            auto& e=entries[i];
            auto axes=e.axes();
            auto& dst=instanceData.emplace_back();
            dst.clip[15]=1;
            for(int r=0;r<3;r++){
                double delta=e.pos[r]-center[r];
                dst.clip[12+r]=dst.rows[r][3]=float(delta);
                dst.rgb[r]=float(e.tint[r]/255.);
                for(int c=0;c<3;c++){
                    dst.clip[4*c+r]=dst.rows[r][c]=float(axes[c][r]*e.scale[c]);
                    dst.normal[c][r]=float(axes[c][r]/e.scale[c]);
                }
                auto extend=[&](const phys::Bounds& box){
                    double size=std::abs(delta);
                    for(int c=0;c<3;c++)size+=std::abs(dst.rows[r][c])*(std::abs(box.center[c])+box.size[c]*.5);
                    half[r]=std::max(half[r],size);
                };
                extend(base->data.mesh->bounds);
                if(base->data.lods)for(auto& level:base->data.lods->levels)extend(level.second.mesh->bounds);
            }
        }
        for(int r=0;r<3;r++)stream->bounds.size[r]=2*half[r];
        gl.GenBuffers(1,&stream->id);
        metrics::liveBuffers.insert(stream->id);
        gl.BindBuffer(GL_ARRAY_BUFFER,stream->id);
        gl.BufferData(GL_ARRAY_BUFFER,GLsizeiptr(instanceData.size()*sizeof(Instance)),instanceData.data(),GL_STATIC_DRAW);
        gl.BindBuffer(GL_ARRAY_BUFFER,0);
        stream->count=GLsizei(instanceData.size());
        cell.stream=stream;
        cell.visibility.reset();
        ++stats.staticUploads;
    }
    void render(){
        requireCopySource(*base);
        if(base->player || base->data.facingMode)throw py::value_error("TRE static instances require fixed geometry and rotation.");
        base->refresh();
        auto model=base->data;
        if(model.mesh->revision!=meshRevision){
            for(auto& pair:cells)pair.second.stream.reset();
            meshRevision=model.mesh->revision;
        }
        if(!prepareView(model))return;
        model.rot={};model.scale={1,1,1};model.color={255,255,255};
        for(auto& pair:cells){
            auto& cell=pair.second;
            for(int i=0;i<3;i++)model.pos[i]=(pair.first[i]+.5)*width-origin[i];
            if(!cell.stream)upload(cell,model.pos);
            if(base->data.occlusion){
                if(!cell.visibility)cell.visibility=std::make_shared<metrics::Occlusion>();
                model.occlusion=cell.visibility;
            }
            DrawBasis(model).submit(model,nullptr,cell.stream);
        }
        if(!lighting.enabled && !model.ordered)flushScene();
    }
};
std::vector<std::weak_ptr<StaticInstances>> staticSets;
void bindStatic(py::module_& m,py::class_<Model>& cls){
    py::class_<StaticInstances>(m,"StaticInstances")
        .def("render",&StaticInstances::render)
        .def("__len__",[](StaticInstances& s){return s.entries.size();})
        .def("update",&StaticInstances::set,py::arg("index"),py::arg("pos"),py::arg("rotation")=py::none(),
             py::arg("scale")=py::none(),py::arg("color")=py::none());
    cls.def("staticInstances",[](Model& model,const Triples& positions,const Angles& rotations,
                                  const Angles& scales,const Tints& colors,double width){
        requireCopySource(model);
        validateInstances(positions,rotations,scales,colors);
        if(!(width>0 && std::isfinite(width)))throw py::value_error("Expected positive cell size");
        auto set=std::make_shared<StaticInstances>();
        set->base=model.shared_from_this();
        set->width=width;
        auto pose=model.data;
        for(size_t i=0;i<positions.size();i++){
            instancePose(pose,i,positions,rotations,scales,colors);
            set->entries.push_back({pose,pose.color});
            set->cells[set->key(pose.pos)].ids.push_back(i);
        }
        staticSets.erase(std::remove_if(staticSets.begin(),staticSets.end(),[](auto& w){return w.expired();}),staticSets.end());
        staticSets.push_back(set);
        return set;
    },py::arg("positions"),py::arg("rotations")=py::none(),py::arg("scales")=py::none(),
       py::arg("colors")=py::none(),py::arg("cellSize")=16.);
    m.def("rebaseOrigin",[](V3 offset){
        requireGL();
        finiteValues(offset);
        flushScene();
        auto shift=[&](V3& p){for(int i=0;i<3;i++)p[i]-=offset[i];};
        for(auto& w:g_models)if(auto p=w.lock())shift(p->data.pos);
        for(auto& w:staticSets)if(auto set=w.lock()){
            for(auto& e:set->entries)shift(e.pos);
            for(int i=0;i<3;i++)set->origin[i]+=offset[i];
        }
        for(auto& w:emitters)if(auto p=w.lock();p && p->model){
            shift(p->position);
            for(auto& particle:p->points)shift(particle.pos);
        }
        shift(g_camera.pos);
        for(auto& pair:windows::all)if(pair.first!=windows::current)shift(pair.second.camera.pos);
        shadows.valid=false;
    },py::arg("offset"));
}
