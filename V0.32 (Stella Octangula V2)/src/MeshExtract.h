#pragma once
#include "Assets.h"
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <iomanip>
#include <limits>
#include <locale>
#include <ostream>
#include <stdexcept>
#include <unordered_map>

namespace blue::meshEdit {
// Compact the chosen triangles in the caller's order. Never share mutable
// vertex buffers. The mapping follows index identity (not XYZ position),
// preserving UV seams, normals and hard edges.
inline MeshData extract(const MeshData& mesh,const std::vector<std::size_t>& triangles){
    const auto vertexCount=mesh.vertices.size()/MeshData::stride;
    if(mesh.vertices.size()%MeshData::stride || mesh.indices.size()%3 ||
       (!mesh.normals.empty() && mesh.normals.size()!=vertexCount))
        throw std::invalid_argument("TRE invalid source geometry");
    if(triangles.empty() || triangles.size()>std::size_t(std::numeric_limits<int>::max()/3))
        throw std::invalid_argument("TRE extractTriangles needs a nonempty, representable triangle selection");
    MeshData next;
    next.indices.reserve(triangles.size()*3);
    std::unordered_map<std::uint32_t,std::uint32_t> mapping;
    for(auto triangle:triangles){
        if(triangle>=mesh.indices.size()/3)throw std::out_of_range("TRE triangle selection index out of range");
        for(std::size_t k=0;k<3;++k){
            auto i=mesh.indices[triangle*3+k];
            if(i>=vertexCount)throw std::out_of_range("TRE source vertex index out of range");
            auto [entry,inserted]=mapping.try_emplace(i,static_cast<std::uint32_t>(mapping.size()));
            if(inserted){
                auto begin=mesh.vertices.begin()+std::size_t(i)*MeshData::stride;
                next.vertices.insert(next.vertices.end(),begin,begin+MeshData::stride);
                if(!mesh.normals.empty())next.normals.push_back(mesh.normals[i]);
            }
            next.indices.push_back(entry->second);
        }
    }
    return next;
}

// OBJ records preserve static local coordinates, per-vertex UVs and valid
// normals. Missing (zero) normals follow the existing OBJ loader convention.
inline void writeObj(std::ostream& out,const MeshData& mesh){
    const auto vertexCount=mesh.vertices.size()/MeshData::stride;
    if(!vertexCount || mesh.vertices.size()%MeshData::stride || mesh.indices.empty() ||
       mesh.indices.size()%3 || (!mesh.normals.empty() && mesh.normals.size()!=vertexCount))
        throw std::invalid_argument("TRE invalid OBJ geometry");
    for(float v:mesh.vertices)if(!std::isfinite(v))throw std::invalid_argument("TRE nonfinite OBJ vertex");
    for(auto n:mesh.normals)for(float v:n)if(!std::isfinite(v))throw std::invalid_argument("TRE nonfinite OBJ normal");
    for(auto i:mesh.indices)if(i>=vertexCount)throw std::out_of_range("TRE invalid OBJ vertex index");
    out.imbue(std::locale::classic());
    out<<std::setprecision(std::numeric_limits<float>::max_digits10)<<"# TRE static local geometry\n";
    for(std::size_t i=0;i<vertexCount;++i){
        const auto* v=mesh.vertices.data()+i*MeshData::stride;
        out<<"v "<<v[0]<<" "<<v[1]<<" "<<v[2]<<'\n';
    }
    for(std::size_t i=0;i<vertexCount;++i){
        const auto* v=mesh.vertices.data()+i*MeshData::stride;
        out<<"vt "<<v[3]<<" "<<v[4]<<'\n';
    }
    for(auto n:mesh.normals)out<<"vn "<<n[0]<<" "<<n[1]<<" "<<n[2]<<'\n';
    for(std::size_t offset=0;offset<mesh.indices.size();offset+=3){
        out<<"f";
        for(int k=0;k<3;++k){
            auto i=mesh.indices[offset+k];
            auto obj=std::size_t(i)+1;
            out<<' '<<obj<<'/'<<obj;
            if(!mesh.normals.empty() && mesh.normals[i]!=std::array<float,3>{})out<<'/'<<obj;
        }
        out<<'\n';
    }
    if(!out)throw std::runtime_error("TRE failed to write OBJ geometry");
}
}
