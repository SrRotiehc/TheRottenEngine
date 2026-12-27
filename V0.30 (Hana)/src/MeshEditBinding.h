#pragma once
#include "MeshSlice.h"
// Source data is read only on explicit editing/export calls; no persistent
// CPU copy or readback is added to ordinary rendering/instancing.
const blue::MeshData& staticGeometry(Model& model,blue::MeshData& readback){
    requireGL();
    if(!model.data.mesh)throw std::runtime_error("TRE cannot edit/export an unloaded model.");
    const auto& rig=model.skeleton();
    if(!rig.joints.empty() || !rig.clips.empty() || model.data.skin)
        throw py::value_error("TRE mesh extraction/export requires static, non-animated geometry.");
    if(model.player)return model.player->source(); // includes pending vertex edits, excludes pose
    readback=readGeometry(*model.data.mesh);
    return readback;
}

std::shared_ptr<Model> createMeshPiece(Model& source,const blue::MeshData& selected,
                                      const std::vector<std::size_t>& triangles,const char* label){
    source.follow();
    const auto& old=*source.data.material;
    if(old.batches.empty())throw py::value_error("TRE mesh extraction requires material ranges.");
    auto material=std::make_shared<MaterialSet>();
    // Keep the immutable original texture owner alive without duplicating or
    // deleting GL names. Repeated extractions retain the original owner, not
    // an unbounded chain. Per-object texture overrides are still independent.
    material->backing=old.backing?old.backing:source.data.material;
    material->source=old.source;
    material->tiles=old.tiles;
    material->binaryAlpha=old.binaryAlpha;
    for(std::size_t i=0;i<triangles.size();++i){
        auto offset=triangles[i]*3;
        const Batch* batch=nullptr;
        if(old.batches.size()==1 && old.batches.front().first==0)batch=&old.batches.front();
        else for(const auto& b:old.batches)
            if(offset>=b.first && offset+3<=std::size_t(b.first)+b.count){batch=&b;break;}
        if(!batch)throw py::value_error("TRE selected triangle is outside all material ranges.");
        auto& batches=material->batches;
        if(!batches.empty() && batches.back().texture==batch->texture &&
           batches.back().normalMap==batch->normalMap && batches.back().color==batch->color)
            batches.back().count+=3;
        else{
            auto next=*batch;
            next.first=static_cast<std::uint32_t>(i*3);
            next.count=3;
            batches.push_back(next);
        }
    }
    auto output=std::make_shared<Model>();
    output->data=source.data;
    output->data.mesh=uploadModelMesh(selected,label);
    output->data.material=std::move(material);
    output->data.skin.reset();
    output->data.lods.reset();
    output->data.occlusion.reset();
    forgetReleasedModels();
    output->queryOrder=nextModelQueryOrder++;
    g_models.push_back(output);
    output->registered=true;
    return output;
}

std::shared_ptr<Model> extractTriangles(Model& source,const std::vector<std::size_t>& triangles){
    blue::MeshData buffer;
    const auto& geometry=staticGeometry(source,buffer);
    auto selected=blue::meshEdit::extract(geometry,triangles);
    return createMeshPiece(source,selected,triangles,"extracted triangles");
}

py::tuple sliceModel(Model& source,phys::Vec point,phys::Vec normal,double epsilon){
    blue::MeshData buffer;
    const auto& geometry=staticGeometry(source,buffer);
    auto pieces=blue::meshEdit::slice(geometry,point,normal,epsilon);
    std::shared_ptr<Model> positive,negative;
    if(!pieces.positive.mesh.indices.empty())
        positive=createMeshPiece(source,pieces.positive.mesh,pieces.positive.original,"positive slice");
    if(!pieces.negative.mesh.indices.empty())
        negative=createMeshPiece(source,pieces.negative.mesh,pieces.negative.original,"negative slice");
    return py::make_tuple(positive,negative);
}

void exportModelObj(Model& model,const std::string& path,bool overwrite){
    if(path.empty() || path.find('\0')!=std::string::npos || path.find("://")!=std::string::npos)
        throw py::value_error("TRE exportOBJ expects a local .obj path.");
    auto f=std::filesystem::u8path(path);
    auto ext=f.extension().u8string();
    std::transform(ext.begin(),ext.end(),ext.begin(),[](unsigned char c){return char(std::tolower(c));});
    if(ext!=".obj")throw py::value_error("TRE exportOBJ requires a .obj extension.");
    std::error_code ec;
    // Reject directories and symlinks even when overwrite is requested.
    auto status=std::filesystem::symlink_status(f,ec);
    if(std::filesystem::exists(status) && !std::filesystem::is_regular_file(status))
        throw py::value_error("TRE exportOBJ requires a regular file path.");
    if(ec && ec!=std::errc::no_such_file_or_directory)
        throw std::runtime_error("TRE could not inspect OBJ output path.");
    if(!f.parent_path().empty() && !std::filesystem::is_directory(f.parent_path()))
        throw py::value_error("TRE OBJ output directory does not exist.");
    blue::MeshData buffer;
    const auto& geometry=staticGeometry(model,buffer);
    std::ostringstream contents;
    blue::meshEdit::writeObj(contents,geometry);
    // Python's exclusive creation mode avoids a check-then-truncate race by
    // default. The with block also guarantees close on output errors.
    auto file=py::module_::import_("builtins").attr("open")(path,overwrite?"w":"x",
        py::arg("encoding")="utf-8",py::arg("newline")="\n");
    try{file.attr("write")(contents.str());}
    catch(...){try{file.attr("close")();}catch(...){}throw;}
    file.attr("close")();
}

void bindMeshEdit(py::class_<Model>& cls){
    cls.def("extractTriangles",&extractTriangles,py::arg("triangles"),
        "Copy selected zero-based static triangle indices into an independent ordinary Model.")
       .def("slicePlane",&sliceModel,py::arg("point"),py::arg("normal"),py::arg("epsilon")=1e-6,
        "Cut static local geometry by a plane. Return (positive, negative) Models or None for an empty half. Open cut: no caps.")
       .def("exportOBJ",&exportModelObj,py::arg("path"),py::arg("overwrite")=false,
        "Export static local geometry, UVs and normals as OBJ (no materials, textures or transforms).");
}
