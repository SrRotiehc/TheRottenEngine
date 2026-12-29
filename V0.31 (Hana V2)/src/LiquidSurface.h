#pragma once
#include "WaveGrid.h"

// Height field is CPU-only fixed-step simulation. The model is an ordinary
// immutable-render-snapshot mesh; reuse its index buffer whenever safe.
class LiquidSurface {
    blue::WaveGrid waves;
    std::shared_ptr<Model> model;
    blue::MeshData geometry;
    std::uint64_t uploaded=0;
    void check()const{
        if(!model||!model->data.mesh||!g_glAlive)
            throw std::runtime_error("TRE liquid surface is unloaded.");
    }
    void updateGeometry(){
        const auto cols=waves.columns,rows=waves.rows;
        for(int j=0;j<rows;++j)for(int i=0;i<cols;++i){
            auto n=std::size_t(j)*cols+i;
            geometry.vertices[n*blue::MeshData::stride+1]=float(waves.at(i,j));
            double x=-waves.slopeX(i,j),z=-waves.slopeZ(i,j);
            double length=std::hypot(x,1.,z);
            geometry.normals[n]={float(x/length),float(1/length),float(z/length)};
        }
    }
    void upload(){
        if(uploaded==waves.revision())return;
        updateGeometry();
        auto& mesh=model->data.mesh;
        if(!mesh.unique()){
            // The previous mesh might still be in a queued layer/shadow pass.
            // Never mutate already submitted geometry.
            mesh=uploadModelMesh(geometry,"liquid surface");
        }else{
            while(glGetError()!=GL_NO_ERROR){}
            auto stream=[](GLuint id,const auto& data){
                gl.BindBuffer(GL_ARRAY_BUFFER,id);
                gl.BufferData(GL_ARRAY_BUFFER,GLsizeiptr(data.size()*sizeof(data[0])),data.data(),GL_STREAM_DRAW);
            };
            stream(mesh->vbo,geometry.vertices);
            stream(mesh->normals,geometry.normals);
            gl.BindBuffer(GL_ARRAY_BUFFER,0);
            if(glGetError()!=GL_NO_ERROR)
                throw std::runtime_error("TRE could not upload liquid surface.");
            mesh->bounds=phys::Bounds::fromVertices(geometry.vertices.data(),mesh->vertexCount,blue::MeshData::stride);
            mesh->revision=++nextRevision;
        }
        uploaded=waves.revision();
    }
public:
    LiquidSurface(blue::Pixel size,std::array<int,2> grid,phys::Vec pos,
                  double speed,double damping,double maxHeight,Color color,
                  float opacity,bool lit,py::handle texture)
        :waves(size[0],size[1],grid[0],grid[1],speed,damping,maxHeight),
         model(std::make_shared<Model>()){
        checkTextureThread();
        auto& data=model->data;
        data.pos=finiteValues(pos,"liquid position");
        data.color=checkColor(color);
        data.opacity=modelOpacity(opacity);
        data.transparent=opacity<1||!texture.is_none();
        data.lit=lit;
        data.castShadow=false; // no expensive moving shadow map by default
        data.receiveShadow=lit;
        if(!texture.is_none())data.material->source=textureSource(texture,true);
        if(!texture.is_none()&&!data.material->source)
            throw py::value_error("TRE expected a liquid surface texture.");
        const auto cols=waves.columns,rows=waves.rows;
        geometry.vertices.reserve(std::size_t(cols)*rows*blue::MeshData::stride);
        geometry.normals.resize(std::size_t(cols)*rows,{0,1,0});
        geometry.indices.reserve(std::size_t(cols-1)*(rows-1)*6);
        for(int j=0;j<rows;++j)for(int i=0;i<cols;++i){
            geometry.vertices.insert(geometry.vertices.end(),{float(waves.x(i)),0,float(waves.z(j)),
                                     float(i)/float(cols-1),float(j)/float(rows-1)});
            if(i+1<cols&&j+1<rows){
                std::uint32_t a=std::uint32_t(j*cols+i),b=a+1,c=a+cols,d=c+1;
                geometry.indices.insert(geometry.indices.end(),{a,c,b,b,c,d});
            }
        }
        geometry.hasUV=true;
        data.mesh=uploadModelMesh(geometry,"liquid surface");
        data.material->batches.push_back({0,std::uint32_t(geometry.indices.size()),0,{1,1,1,1}});
        uploaded=waves.revision();
        forgetReleasedModels();
        g_models.push_back(model);
    }
    void splash(double x,double z,double strength,double radius){
        check();waves.splash(x-model->data.pos[0],z-model->data.pos[2],strength,radius);
    }
    py::object height(double x,double z)const{
        check();
        if(!std::isfinite(x)||!std::isfinite(z))throw py::value_error("TRE liquid height requires finite coordinates.");
        double h=0;
        if(!waves.sample(x-model->data.pos[0],z-model->data.pos[2],h))return py::none();
        return py::cast(h+model->data.pos[1]);
    }
    double energy()const{check();return waves.energy();}
    void step(double dt){check();waves.step(dt);}
    void reset(){check();waves.reset();}
    void render(){check();checkTextureThread();upload();model->render();}
    void unload(){if(model&&model->data.mesh){checkTextureThread();model->unload();}}
};

void bindLiquid(py::module_& m){
    py::class_<LiquidSurface>(m,"LiquidSurface")
        .def("splash",&LiquidSurface::splash,py::arg("x"),py::arg("z"),py::arg("strength")=1.,py::arg("radius")=.5)
        .def("height",&LiquidSurface::height,py::arg("x"),py::arg("z"))
        .def("energy",&LiquidSurface::energy)
        .def("step",&LiquidSurface::step,py::arg("dt"))
        .def("reset",&LiquidSurface::reset)
        .def("render",&LiquidSurface::render)
        .def("unload",&LiquidSurface::unload);
    m.def("createLiquidSurface",[](blue::Pixel size,std::array<int,2> grid,phys::Vec pos,
                                  double waveSpeed,double damping,double maxHeight,Color color,float opacity,bool lit,py::handle texture){
        return std::make_shared<LiquidSurface>(size,grid,pos,waveSpeed,damping,maxHeight,color,opacity,lit,texture);
    },py::arg("size")=blue::Pixel{10,10},py::arg("grid")=std::array<int,2>{33,33},
      py::arg("pos")=phys::Vec{},py::kw_only(),py::arg("waveSpeed")=2.,py::arg("damping")=.5,
      py::arg("maxHeight")=1.,py::arg("color")=Color{50,130,180},py::arg("opacity")=.8f,
      py::arg("lit")=true,py::arg("texture").none()=py::none());
}
