#include "../src/WaveGrid.h"
#include <cassert>
#include <cmath>
#include <iostream>
#include <limits>
using blue::WaveGrid;
static double sample(const WaveGrid& grid,double x,double z){double h=0;assert(grid.sample(x,z,h));return h;}
static WaveGrid run(int fps,double damping){
    WaveGrid g(8,8,33,33,2,damping,2);
    g.splash(0,0,2,.6);
    double before=g.energy();
    assert(before>0);
    for(int i=0;i<fps;++i)g.step(1./fps);
    if(damping>1)assert(g.energy()<before);
    return g;
}
int main(){
    WaveGrid g(8,8,33,33,2,0,2);
    assert(g.revision()==0 && g.energy()==0);
    g.step(.5);
    assert(g.revision()==0);
    g.splash(0,0,2,.5);
    assert(sample(g,0,0)==0);
    g.step(.1);
    assert(sample(g,0,0)>0 && sample(g,.5,0)>0);
    assert(sample(g,4,0)==0 && sample(g,0,4)==0);
    double outside=0;
    assert(!g.sample(4.01,0,outside));
    // Match the first triangle's exact affine interpolation.
    assert(std::abs(sample(g,.05,.05)-(.6*g.at(16,16)+.2*g.at(17,16)+.2*g.at(16,17)))<1e-12);
    auto a=run(30,2),b=run(144,2),undamped=run(60,0);
    for(int j=0;j<a.rows;++j)for(int i=0;i<a.columns;++i)assert(a.at(i,j)==b.at(i,j));
    assert(a.energy()<undamped.energy());
    g.reset();
    assert(g.energy()==0 && sample(g,0,0)==0);
    WaveGrid clipped(2,2,9,9,1,0,.1);
    clipped.splash(0,0,1000,.5);
    for(int t=0;t<120;++t)clipped.step(1./120);
    for(int j=0;j<clipped.rows;++j)for(int i=0;i<clipped.columns;++i)
        assert(std::isfinite(clipped.at(i,j))&&std::abs(clipped.at(i,j))<=.1);
    WaveGrid tiny(2,2,9,9,1,1,1);
    tiny.splash(.12,.12,1,.000001);
    tiny.step(.1);
    assert(tiny.energy()>0);
    bool bad=false;
    try{WaveGrid unstable(.01,.01,129,129,1000,0,1);}catch(const std::invalid_argument&){bad=true;}
    assert(bad);
    bad=false;try{g.step(std::numeric_limits<double>::quiet_NaN());}catch(const std::invalid_argument&){bad=true;}
    assert(bad);
    std::cout<<"LIQUID_NATIVE_OK\n";
}
