#pragma once
#include <random>
struct Particles {
    struct Point { V3 pos{},v{}; double age=0; };
    std::shared_ptr<Model> model;
    std::shared_ptr<Hud> hud;
    std::vector<Point> points;
    std::mt19937 random;
    V3 position{},speed{},spread{},gravity{};
    blue::Pixel pivot{.5,.5};
    double orbit=0,spin=0,life=0,elapsed=0,rate=-1,credit=0,airDrag=0;
    size_t next=0;
    float endSize=1,endAlpha=1,alpha=1;
    Color start{255,255,255},end=start;
    bool wrap=false,paused=false;
    std::uint64_t last=0;
    double jitter(){return std::generate_canonical<double,32>(random)*2-1;}
    void reset(Point& p){
        p={};
        p.pos=position;
        for(int i=0;i<3;i++)p.v[i]=spread[i]*jitter();
    }
    void emit(int count){
        if(count<0)throw py::value_error("Expected nonnegative particle count.");
        for(size_t i=0;i<std::min(size_t(count),points.size());i++){
            reset(points[next++%points.size()]);
        }
    }
    void simulate(double dt){
        if(dt<=0 || paused)return;
        elapsed+=dt;
        if(rate>0){
            credit+=rate*dt;
            emit(int(credit)); credit-=std::floor(credit);
        }
        double a=orbit*dt*pi_val/180,c=std::cos(a),s=std::sin(a);
        double cx=w_x*pivot[0],cy=w_y*pivot[1];
        V3 wind=airDrag>0?(hud?hudPhysics::world.wind():physicsWorld.wind()):V3{};
        for(auto& p:points){
            if(p.age<0)continue;
            p.age+=dt;
            if(life>0 && p.age>=life){
                if(rate>=0){p.age=-1;continue;}
                reset(p);
            }
            if(orbit){
                double x=p.pos[0]-cx,y=p.pos[1]-cy;
                p.pos[0]=cx+x*c-y*s;
                p.pos[1]=cy+x*s+y*c;
            }
            if(airDrag>0){
                V3 velocity;
                for(int k=0;k<3;k++)velocity[k]=speed[k]+p.v[k];
                auto result=phys::airAdvance(velocity,gravity,wind,airDrag,dt);
                for(int k=0;k<3;k++){p.pos[k]+=result.displacement[k];p.v[k]=result.velocity[k]-speed[k];}
            }else for(int k=0;k<3;k++){
                p.pos[k]+=(speed[k]+p.v[k]+.5*gravity[k]*dt)*dt;
                p.v[k]+=gravity[k]*dt;
            }
            if(wrap){
                auto repeat=[](double x,double size){return x-size*std::floor(x/size);};
                p.pos[0]=repeat(p.pos[0],w_x);
                p.pos[1]=repeat(p.pos[1],w_y);
            }
        }
    }
    void render(){
        requireGL();
        if(last!=simulationFrame){simulate(frame.delta);last=simulationFrame;}
        Hud_set h;
        Model_set m;
        if(hud){hud->refresh();h=hud->data;}
        else {
            requireCopySource(*model);model->refresh();m=model->data;
            if(!prepareView(m))return;
        }
        for(auto& p:points){
            if(p.age<0)continue;
            double t=life>0?p.age/life:0;
            float size=float(1+t*(endSize-1)),opacity=float(alpha+t*(endAlpha-alpha));
            if(size<=0 || opacity<=0)continue;
            Color tint;
            for(int k=0;k<3;k++)tint[k]=start[k]+t*(end[k]-start[k]);
            if(hud){
                h.pos={p.pos[0],p.pos[1]};
                h.color=tint;h.opacity=opacity;
                h.rot=hud->data.rot+spin*p.age;
                for(int k=0;k<2;k++)h.size[k]=hud->data.size[k]*size;
                drawHud(h,true);
            }else{
                m.pos=p.pos;
                m.rot[2]=float(wrapAngle(model->data.rot[2]+spin*p.age));
                m.color=tint;m.opacity=opacity;
                for(int k=0;k<3;k++)m.scale[k]=model->data.scale[k]*size;
                DrawBasis(m).submit(m,nullptr);
            }
        }
        if(!lighting.enabled && !hud && !m.ordered)flushScene();
    }
};
std::vector<std::weak_ptr<Particles>> emitters;
void bindParticles(py::module_& m){
    m.def("_particles",[](py::handle templateObject,int count,uint32_t seed){
        if(count<=0 || count>1000000)throw py::value_error("Particle capacity must be in [1,1000000].");
        auto p=std::make_shared<Particles>();
        p->random.seed(seed);
        if(py::isinstance<Hud>(templateObject)){
            p->hud=py::cast<std::shared_ptr<Hud>>(templateObject);
            p->start=p->end=p->hud->data.color;
        }else{
            p->model=py::cast<std::shared_ptr<Model>>(templateObject);
            if(p->model->player)throw py::value_error("Particles require static geometry.");
            p->start=p->end=p->model->data.color;
        }
        p->points.resize(count);
        emitters.erase(std::remove_if(emitters.begin(),emitters.end(),[](auto& w){return w.expired();}),emitters.end());
        emitters.push_back(p);
        return p;
    });
    py::class_<Particles>(m,"Particles")
        .def("wrap",[](Particles& p,bool on){
            if(!p.hud)throw py::value_error("Screen wrapping needs 2D particles");
            if(on && !p.wrap)for(auto& e:p.points){
                e.pos={(1+p.jitter())*.5*w_x,(1+p.jitter())*.5*w_y,0};
            }
            p.wrap=on;
        },py::arg("on")=true)
        .def("pos",[](Particles& p,double x,double y,double z){
            p.position=finiteValues<3>({x,y,z});
            if(!p.life && p.rate<0)for(auto& e:p.points)p.reset(e);
        },py::arg("x"),py::arg("y"),py::arg("z")=0.)
        .def("velocity",[](Particles& p,double x,double y,double z){p.speed=finiteValues<3>({x,y,z});},
            py::arg("x"),py::arg("y"),py::arg("z")=0.)
        .def("airDrag",[](const Particles& p){return p.airDrag;})
        .def("airDrag",[](Particles& p,double n){p.airDrag=phys::validAirDrag(n);},py::arg("coefficient"))
        .def("gravity",[](Particles& p,double x,double y,double z){p.gravity=finiteValues<3>({x,y,z});},
            py::arg("x"),py::arg("y"),py::arg("z")=0.)
        .def("spread",[](Particles& p,double x,double y,double z){p.spread=finiteValues<3>({x,y,z});},
            py::arg("x"),py::arg("y"),py::arg("z")=0.)
        .def("angularVelocity",[](Particles& p,double degrees,blue::Pixel pivot){
            if(!std::isfinite(degrees))throw py::value_error("Expected finite angular speed.");
            p.orbit=degrees;p.pivot=finiteValues(pivot);
        },py::arg("degrees"),py::arg("pivot")=blue::Pixel{.5,.5})
        .def("spin",[](Particles& p,double v){
            if(!std::isfinite(v))throw py::value_error("Expected finite spin.");
            p.spin=v;
        },py::arg("degrees"))
        .def("lifetime",[](Particles& p,double seconds){
            if(!(seconds>0 && std::isfinite(seconds)))throw py::value_error("Expected positive lifetime");
            p.life=seconds;
        },py::arg("seconds"))
        .def("emission",[](Particles& p,double rate){
            if(!(rate>=0 && rate<=1e6))throw py::value_error("Expected 0 to 1000000 particles per second.");
            if(p.rate<0)for(auto& item:p.points)item.age=-1;
            p.rate=rate;
        },py::arg("rate"))
        .def("emit",&Particles::emit,py::arg("count"))
        .def("colorOverLife",[](Particles& p,Color from,Color to){p.start=checkColor(from);p.end=checkColor(to);},
            py::arg("start"),py::arg("end"))
        .def("sizeOverLife",[](Particles& p,float multiplier){
            if(!(multiplier>=0 && std::isfinite(multiplier)))throw py::value_error("Expected nonnegative multiplier.");
            p.endSize=multiplier;
        },py::arg("endScale"))
        .def("opacityOverLife",[](Particles& p,float from,float to){p.alpha=hudOpacity(from);p.endAlpha=hudOpacity(to);},
            py::arg("start"),py::arg("end"))
        .def("pause",[](Particles& p,bool on){p.paused=on;},py::arg("on")=true)
        .def("render",&Particles::render);
}
