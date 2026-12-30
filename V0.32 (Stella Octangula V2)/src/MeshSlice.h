#pragma once
#include "MeshExtract.h"
#include <array>
#include <cstdint>

namespace blue::meshEdit {
using SliceVec=std::array<double,3>;
struct SlicePiece {
    MeshData mesh;
    // One original triangle identifier per emitted triangle, for material remapping.
    std::vector<std::size_t> original;
};
struct SliceResult { SlicePiece positive,negative; };

inline double norm(SliceVec p){return std::hypot(p[0],p[1],p[2]);}
inline SliceVec subtract(SliceVec a,SliceVec b){return {a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
inline SliceVec cross(SliceVec a,SliceVec b){
    return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};
}

inline SliceResult slice(const MeshData& source,SliceVec point,SliceVec normal,double epsilon){
    const auto count=source.vertices.size()/MeshData::stride;
    if(!count || source.vertices.size()%MeshData::stride || source.indices.empty() ||
       source.indices.size()%3 || (!source.normals.empty() && source.normals.size()!=count))
        throw std::invalid_argument("TRE invalid slice source geometry");
    const double scale=std::max({std::abs(normal[0]),std::abs(normal[1]),std::abs(normal[2])});
    if(!(scale>0 && std::isfinite(scale)) || !std::isfinite(epsilon) || epsilon<0)
        throw std::invalid_argument("TRE slice requires a nonzero finite normal and finite epsilon >= 0");
    for(auto x:point)if(!std::isfinite(x))throw std::invalid_argument("TRE slice plane point must be finite");
    for(auto& x:normal){
        if(!std::isfinite(x))throw std::invalid_argument("TRE slice normal must be finite");
        x/=scale;
    }
    const double len=norm(normal);
    for(auto& x:normal)x/=len;
    for(float x:source.vertices)if(!std::isfinite(x))throw std::invalid_argument("TRE slice vertex must be finite");
    for(auto n:source.normals)for(float x:n)if(!std::isfinite(x))throw std::invalid_argument("TRE slice normal must be finite");
    for(auto i:source.indices)if(i>=count)throw std::out_of_range("TRE slice invalid source index");

    std::vector<double> distances(count);
    std::vector<int> signs(count);
    for(std::size_t i=0;i<count;++i){
        auto v=source.vertices.data()+MeshData::stride*i;
        auto d=(double(v[0])-point[0])*normal[0]+(double(v[1])-point[1])*normal[1]+(double(v[2])-point[2])*normal[2];
        if(!std::isfinite(d))throw std::invalid_argument("TRE slice plane distance exceeds numeric range");
        distances[i]=d;
        signs[i]=d>epsilon?1:(d< -epsilon?-1:0);
    }

    // Canonical source edge keys make adjacent triangles produce the same
    // intersection position while preserving seams distinguished by indices.
    struct Corner { std::uint32_t a,b; };
    auto corner=[](std::uint32_t a,std::uint32_t b){return Corner{std::min(a,b),std::max(a,b)};};
    auto key=[](Corner c){return (std::uint64_t(c.a)<<32)|c.b;};
    struct Vertex{
        std::array<float,MeshData::stride> data{};
        std::array<float,3> normal{};
    };
    auto interpolate=[&](Corner c){
        Vertex v;
        auto a=source.vertices.data()+MeshData::stride*c.a;
        auto b=source.vertices.data()+MeshData::stride*c.b;
        if(c.a==c.b){
            std::copy_n(a,MeshData::stride,v.data.begin());
            if(!source.normals.empty())v.normal=source.normals[c.a];
            return v; // original near-plane vertices are retained, not displaced
        }
        // Opposite signed distances; ratio avoids overflow in a-b for
        // distant planes and yields the same value regardless of edge order.
        double da=std::abs(distances[c.a]),db=std::abs(distances[c.b]);
        double t=da>=db?1/(1+db/da):(da/db)/(1+da/db);
        for(std::size_t j=0;j<MeshData::stride;++j)
            v.data[j]=float((1-t)*double(a[j])+t*double(b[j]));
        if(!source.normals.empty() && source.normals[c.a]!=std::array<float,3>{} &&
           source.normals[c.b]!=std::array<float,3>{}){
            SliceVec n;
            for(int j=0;j<3;++j)n[j]=(1-t)*source.normals[c.a][j]+t*source.normals[c.b][j];
            auto length=norm(n);
            if(length>1e-12)for(int j=0;j<3;++j)v.normal[j]=float(n[j]/length);
        }
        return v;
    };
    SliceResult result;
    struct Writer{
        SlicePiece& piece;
        std::unordered_map<std::uint64_t,std::uint32_t> mapped;
    };
    Writer writers[]={{result.positive,{}},{result.negative,{}}};
    auto emit=[&](Writer& writer,Corner a,Corner b,Corner c,std::size_t original){
        if(key(a)==key(b) || key(a)==key(c) || key(b)==key(c))return;
        auto va=interpolate(a),vb=interpolate(b),vc=interpolate(c);
        auto position=[](const Vertex& v)->SliceVec{return {v.data[0],v.data[1],v.data[2]};};
        auto ab=subtract(position(vb),position(va)),ac=subtract(position(vc),position(va)),bc=subtract(position(vc),position(vb));
        auto length=std::max({norm(ab),norm(ac),norm(bc)});
        // Suppress zero-area and numerically degenerate triangles after
        // converting to the same float representation uploaded to the GPU.
        double area=norm(cross(ab,ac));
        if(!(area>std::max(epsilon*epsilon,8*std::numeric_limits<double>::epsilon()*length*length)))return;
        auto& mesh=writer.piece.mesh;
        if(mesh.indices.size()>std::size_t(std::numeric_limits<int>::max())-3)
            throw std::length_error("TRE sliced mesh exceeds the index limit");
        auto append=[&](Corner p,const Vertex& v){
            auto [entry,inserted]=writer.mapped.try_emplace(key(p),static_cast<std::uint32_t>(writer.mapped.size()));
            if(inserted){
                mesh.vertices.insert(mesh.vertices.end(),v.data.begin(),v.data.end());
                if(!source.normals.empty())mesh.normals.push_back(v.normal);
            }
            mesh.indices.push_back(entry->second);
        };
        append(a,va);append(b,vb);append(c,vc);
        writer.piece.original.push_back(original);
    };
    for(std::size_t offset=0;offset<source.indices.size();offset+=3){
        const auto* ids=source.indices.data()+offset;
        bool coplanar=signs[ids[0]]==0 && signs[ids[1]]==0 && signs[ids[2]]==0;
        for(int side=0;side<2;++side){
            if(coplanar && side==1)continue; // avoid duplicate coincident surfaces
            int want=side==0?1:-1;
            std::array<Corner,4> polygon{};
            std::size_t n=0;
            for(int i=0;i<3;++i){
                auto a=ids[i],b=ids[(i+1)%3];
                if(signs[a]==0 || signs[a]==want)polygon[n++]=corner(a,a);
                if(signs[a]*signs[b]<0)polygon[n++]=corner(a,b);
            }
            for(std::size_t i=1;i+1<n;++i)
                emit(writers[side],polygon[0],polygon[i],polygon[i+1],offset/3);
        }
    }
    return result;
}
}
