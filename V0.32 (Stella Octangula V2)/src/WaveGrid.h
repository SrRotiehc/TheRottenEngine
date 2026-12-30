#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <vector>

namespace blue {
class WaveGrid {
    static constexpr double tick=1./120.;
    double dx,dz,speed,damping,maxHeight,accumulator=0;
    unsigned subdivisions=1;
    bool active=false;
    std::vector<double> heights,velocities;
    std::uint64_t version=0;
    std::size_t index(int i,int j)const{return std::size_t(j)*columns+i;}
    bool inside(double x,double z)const{
        return std::isfinite(x)&&std::isfinite(z)&&std::abs(x)<=width*.5&&std::abs(z)<=length*.5;
    }
    bool evolve(double dt){
        const double cx=speed*speed/(dx*dx),cz=speed*speed/(dz*dz);
        const double decay=std::exp(-damping*dt);
        for(int j=1;j<rows-1;++j)for(int i=1;i<columns-1;++i){
            auto n=index(i,j);
            double h=heights[n];
            double a=cx*(heights[n-1]+heights[n+1]-2*h)+
                     cz*(heights[n-columns]+heights[n+columns]-2*h);
            velocities[n]=(velocities[n]+a*dt)*decay;
        }
        bool changed=false;
        for(int j=1;j<rows-1;++j)for(int i=1;i<columns-1;++i){
            auto n=index(i,j);
            double h=heights[n]+velocities[n]*dt;
            if(h>maxHeight||h< -maxHeight){
                h=std::clamp(h,-maxHeight,maxHeight);
                velocities[n]=0;
            }
            changed|=h!=heights[n];
            heights[n]=h;
        }
        return changed;
    }
public:
    const double width,length;
    const int columns,rows;
    WaveGrid(double w,double l,int cols,int rs,double c,double d,double limit)
        :speed(c),damping(d),maxHeight(limit),width(w),length(l),columns(cols),rows(rs){
        if(!std::isfinite(w)||!std::isfinite(l)||w<.01||l<.01||w>10000||l>10000||
           cols<3||rs<3||cols>129||rs>129)
            throw std::invalid_argument("TRE liquid size must be in [.01,10000], grid in [3,129] per axis.");
        if(!std::isfinite(c)||!std::isfinite(d)||!std::isfinite(limit)||
           c<=0||c>1000||d<0||d>100||limit<=0||limit>1000)
            throw std::invalid_argument("TRE liquid waveSpeed (0,1000], damping [0,100], maxHeight (0,1000] required.");
        dx=w/(cols-1);dz=l/(rs-1);
        // Explicit 2D wave-equation CFL stability condition, with margin.
        const double required=std::ceil(c*tick*std::hypot(1/dx,1/dz)/.7);
        if(required>8)throw std::invalid_argument("TRE liquid wave speed too high for grid spacing; reduce speed or grid resolution.");
        subdivisions=std::max(1u,unsigned(required));
        heights.resize(std::size_t(cols)*rs);
        velocities.resize(heights.size());
    }
    std::uint64_t revision()const{return version;}
    double x(int i)const{return -width*.5+i*dx;}
    double z(int j)const{return -length*.5+j*dz;}
    double at(int i,int j)const{return heights[index(i,j)];}
    void splash(double px,double pz,double strength,double radius){
        if(!inside(px,pz)||!std::isfinite(strength)||!std::isfinite(radius)||
           std::abs(strength)>1000||radius<=0||radius>std::max(width,length))
            throw std::invalid_argument("TRE liquid splash requires an in-bounds position, strength [-1000,1000] and positive radius no larger than surface.");
        if(!strength)return;
        const double left=(px+width*.5)/dx,bottom=(pz+length*.5)/dz;
        int i0=std::max(1,int(std::floor(left-radius/dx)));
        int i1=std::min(columns-2,int(std::ceil(left+radius/dx)));
        int j0=std::max(1,int(std::floor(bottom-radius/dz)));
        int j1=std::min(rows-2,int(std::ceil(bottom+radius/dz)));
        bool affected=false;
        auto kick=[&](int i,int j,double s){
            auto& v=velocities[index(i,j)];
            v=std::clamp(v+s,-1000.,1000.);
            affected=true;
        };
        for(int j=j0;j<=j1;++j)for(int i=i0;i<=i1;++i){
            double t=std::hypot(x(i)-px,z(j)-pz)/radius;
            if(t<1){double q=1-t*t;kick(i,j,strength*q*q);}
        }
        // A sub-cell impulse still reaches the nearest interior vertex.
        if(!affected)kick(std::clamp(int(std::round(left)),1,columns-2),
                           std::clamp(int(std::round(bottom)),1,rows-2),strength);
        active=true;
    }
    void step(double seconds){
        if(!std::isfinite(seconds)||seconds<0||seconds>1)
            throw std::invalid_argument("TRE liquid step must be in [0,1] seconds.");
        accumulator+=seconds;
        bool changed=false;
        while(accumulator+tick*1e-9>=tick){
            if(active)for(unsigned k=0;k<subdivisions;++k)changed|=evolve(tick/subdivisions);
            accumulator=std::max(0.,accumulator-tick);
        }
        if(changed)++version;
    }
    void reset(){
        bool changed=std::any_of(heights.begin(),heights.end(),[](double h){return h!=0;});
        std::fill(heights.begin(),heights.end(),0.);
        std::fill(velocities.begin(),velocities.end(),0.);
        active=false;accumulator=0;
        if(changed)++version;
    }
    bool sample(double px,double pz,double& result)const{
        if(!inside(px,pz))return false;
        double u=std::clamp((px+width*.5)/dx,0.,double(columns-1));
        double v=std::clamp((pz+length*.5)/dz,0.,double(rows-1));
        int i=std::min(int(u),columns-2),j=std::min(int(v),rows-2);
        u-=i;v-=j;
        // Use the same diagonal as the rendered triangles, not a bilinear
        // surface that could disagree with the visible piecewise-linear mesh.
        const double a=at(i,j),b=at(i+1,j),c=at(i,j+1),d=at(i+1,j+1);
        result=u+v<=1?a+u*(b-a)+v*(c-a):d+(1-u)*(c-d)+(1-v)*(b-d);
        return true;
    }
    double slopeX(int i,int j)const{
        int a=std::max(i-1,0),b=std::min(i+1,columns-1);
        return (at(b,j)-at(a,j))/((b-a)*dx);
    }
    double slopeZ(int i,int j)const{
        int a=std::max(j-1,0),b=std::min(j+1,rows-1);
        return (at(i,b)-at(i,a))/((b-a)*dz);
    }
    double energy()const{
        double total=0;
        for(int j=0;j<rows;++j)for(int i=0;i<columns;++i){
            double v=velocities[index(i,j)];total+=v*v;
            if(i+1<columns){double t=(at(i+1,j)-at(i,j))/dx;total+=speed*speed*t*t;}
            if(j+1<rows){double t=(at(i,j+1)-at(i,j))/dz;total+=speed*speed*t*t;}
        }
        return .5*total*dx*dz;
    }
};
}
