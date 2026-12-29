#pragma once
void requireCopySource(Model& model);
int deformAxis(const std::string& axis){
    if(axis=="x")return 0;
    if(axis=="y")return 1;
    if(axis=="z")return 2;
    throw py::value_error("TRE deformation axis must be x, y or z.");
}
void deformModel(Model& model,anim::DeformMode mode,double amount,const std::string& axis,
                 double frequency=1,double phase=0){
    requireCopySource(model);
    int a=deformAxis(axis);
    if(model.data.lods && !model.data.lods->levels.empty())
        throw py::value_error("TRE deform the individual mesh before assigning LODs.");
    const auto& rig=model.skeleton();
    if(!rig.joints.empty() || !rig.clips.empty())
        throw py::value_error("TRE deformation requires a static non-skinned mesh.");
    if(model.data.mesh->vertexCount>1024u*1024u || model.data.mesh->indexCount>6u*1024u*1024u)
        throw py::value_error("TRE deformation supports up to 1M vertices and 2M triangles.");
    if(model.player)model.player->applyDeformation(mode,amount,a,frequency,phase);
    else{
        // Don't attach a Player (which changes static-instance eligibility)
        // until the first deformation has been completely validated.
        auto geometry=readGeometry(*model.data.mesh);
        anim::Rig skeleton;
        if(model.rig)skeleton=*model.rig;
        auto next=std::make_unique<anim::Player>(std::move(geometry),std::move(skeleton));
        next->upload=false;
        next->applyDeformation(mode,amount,a,frequency,phase);
        model.player=std::move(next);
        model.rig.reset();
    }
    model.meshEdited();
    // The geometry itself changes. Do not rebuild a rigid skin binding
    // for each wave phase; use the existing CPU pose and streaming path.
    model.cpuOnly=true;
}
void bindMeshDeform(py::class_<Model>& cls){
    cls.def("deformWave",[](Model& m,double amplitude,double frequency,double phase,const std::string& axis){
        deformModel(m,anim::DeformMode::Wave,amplitude,axis,frequency,phase);
    },py::arg("amplitude"),py::arg("frequency")=1.,py::arg("phase")=0.,py::arg("axis")="x",
       "Displace along the next cyclic local axis with a sine wave evaluated from the pre-effect mesh.")
       .def("deformTwist",[](Model& m,double rate,const std::string& axis){
        deformModel(m,anim::DeformMode::Twist,rate,axis);
    },py::arg("degreesPerUnit"),py::arg("axis")="y",
       "Twist local cross-sections about an axis from the pre-effect mesh.")
       .def("deformBend",[](Model& m,double rate,const std::string& axis){
        deformModel(m,anim::DeformMode::Bend,rate,axis);
    },py::arg("degreesPerUnit"),py::arg("axis")="y",
       "Bend a local axis toward the negative next cyclic axis, rejecting folded cross-sections.")
       .def("resetDeformation",[](Model& m){
        requireCopySource(m);
        if(m.player && m.player->resetDeformation()){
            m.meshEdited();
            m.cpuOnly=true;
        }
    }, "Restore the pre-effect geometry without discarding earlier manual edits.");
}
