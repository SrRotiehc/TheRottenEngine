#pragma once
// Reuse immutable GPU geometry from a preloaded model. Both queued draws and
// clones hold shared meshes, so replacing a live handle cannot invalidate
// their geometry. A later edit uses Model's existing copy-on-write path.
void replaceModelMesh(Model& model,Model& source,bool keepMaterial){
    requireGL();
    if(!model.data.mesh || !source.data.mesh || !model.data.material || !source.data.material)
        throw std::runtime_error("TRE replaceMesh() requires two loaded models.");
    if(&model==&source)return;
    auto incompatible=[](const Model& m){
        const auto& rig=m.skeleton();
        // Replacing a rig currently edited/posed by a Player would invalidate
        // its node handles, animation tracks or skinning state. A read-only
        // vertex query on a primitive creates a harmless synthetic-root player.
        return !rig.clips.empty() || !rig.joints.empty() ||
            (m.player && (rig.nodes.size()>1 || !rig.parts.empty()));
    };
    if(incompatible(model) || incompatible(source) || source.data.skin ||
        (source.player && source.player->upload))
        throw py::value_error("TRE replaceMesh() requires static geometry without active rig, skin or pending source edits.");

    // A material range indexes a specific topology. Only a single original
    // range starting at zero can be carried over to arbitrary new geometry.
    // Otherwise adopt the source material and its own matching index ranges.
    auto material=keepMaterial?model.data.material:source.data.material;
    if(material->batches.empty())
        throw py::value_error("TRE replaceMesh() requires a drawable material.");
    if(keepMaterial && (material->batches.size()!=1 || material->batches.front().first!=0))
        throw py::value_error("TRE replaceMesh() cannot retain multiple material ranges; pass keepMaterial=False.");
    if(material->batches.size()==1){
        if(material->batches.front().first!=0)
            throw py::value_error("TRE replaceMesh() needs a single material starting at index zero.");
    }else for(const auto& batch:material->batches){
        if(uint64_t(batch.first)+uint64_t(batch.count)>uint64_t(source.data.mesh->indexCount))
            throw py::value_error("TRE replaceMesh() source material range exceeds the mesh.");
    }
    if(material->source)material->source->check();
    if(model.data.diffuseOverride)model.data.diffuseOverride->check();
    if(model.data.normalOverride)model.data.normalOverride->check();

    // Validate new automatic dimensions before committing any state. Bodies
    // are not detached/recreated: preserve mask, velocity, explicit collider kind,
    // sensor, mass, spin, forces and controller state. Controller colliders
    // are explicitly controlled by the player/crouch APIs, not the mesh.
    auto mesh=source.data.mesh;
    auto sphere=source.player?std::optional<blue::SphereOptions>{}:source.sphereOptions;
    auto bounds=mesh->bounds;
    if(sphere && sphere->full()){
        double d=sphere->radius*2;
        bounds={{},{d,d,d}};
    }
    std::optional<phys::Bounds> collider;
    phys::MeshCollider meshCollider;
    if(model.body && !model.body->controller && (model.autoCollider || model.autoSize || model.autoCenter)){
        phys::Body probe=*model.body;
        if(model.autoCollider)probe.sphere=!source.player && source.sphereMesh;
        if(model.autoSize)probe.local.size=bounds.size;
        if(model.autoCenter)probe.local.center=bounds.center;
        if(probe.mesh){
            meshCollider=source.collisionGeometry();
            probe.useMesh(meshCollider);
        }
        (void)phys::Shape(probe);
        collider=probe.local;
    }

    // Allocate new occlusion state before touching the receiver. A query
    // made for the old shape cannot safely hide the replacement geometry.
    auto occlusion=model.data.occlusion?std::make_shared<metrics::Occlusion>():nullptr;
    auto rig=source.player?std::shared_ptr<anim::Rig>{}:source.rig;
    // A static mesh editor's old backup is topology-specific; discard it on
    // replacement. The source player is untouched and never shares state.
    if(model.player)playingClips.erase(model.player.get());
    model.player.reset();
    model.binding.reset();
    model.cpuOnly=false;
    model.rig=std::move(rig);
    model.data.skin.reset();
    model.data.mesh=std::move(mesh);
    model.data.material=std::move(material);
    model.data.occlusion=std::move(occlusion);
    model.data.blank=!keepMaterial && source.data.blank;
    model.autoAspect=0; // don't turn the new mesh back into a live-source plane
    model.sphereOptions=sphere;
    model.sphereMesh=!source.player && source.sphereMesh;
    if(collider){
        model.poseChanged(); model.body->local=*collider;
        if(meshCollider)model.body->mesh=std::move(meshCollider);
        if(model.autoCollider)model.body->sphere=model.sphereMesh;
    }
}
