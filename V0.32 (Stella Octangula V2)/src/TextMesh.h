#pragma once
#include FT_OUTLINE_H
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <vector>
#include "Assets.h"

namespace blue::textMesh {
struct Point { double x,y; };
inline Point mid(Point a,Point b){return {(a.x+b.x)*.5,(a.y+b.y)*.5};}
inline double distance(Point a,Point b){return std::hypot(a.x-b.x,a.y-b.y);}
inline double lineDistance(Point a,Point b,Point p){
    double length=distance(a,b);
    return length>1e-12?std::abs((b.x-a.x)*(p.y-a.y)-(b.y-a.y)*(p.x-a.x))/length:distance(a,p);
}
struct Edge {
    Point a,b;
    double at(double y)const{return a.x+(b.x-a.x)*(y-a.y)/(b.y-a.y);}
};
struct Outline {
    std::vector<Edge> edges;
    Point first{},last{};
    double inv=1;
    bool open=false,tooLarge=false;
    Point point(const FT_Vector* p)const{return {p->x*inv,p->y*inv};}
    void add(Point p){
        if(distance(last,p)>1e-10){
            if(edges.size()>=4096) {tooLarge=true;return;}
            edges.push_back({last,p});
        }
        last=p;
    }
    void close(){if(open)add(first);open=false;}
    void quad(Point a,Point c,Point b,int depth=0){
        if(tooLarge)return;
        if(depth>=12 || lineDistance(a,b,c)<=.0006){add(b);return;}
        auto ac=mid(a,c),cb=mid(c,b),m=mid(ac,cb);
        quad(a,ac,m,depth+1);quad(m,cb,b,depth+1);
    }
    void cubic(Point a,Point c,Point d,Point b,int depth=0){
        if(tooLarge)return;
        if(depth>=12 || std::max(lineDistance(a,b,c),lineDistance(a,b,d))<=.0006){add(b);return;}
        auto ac=mid(a,c),cd=mid(c,d),db=mid(d,b),l=mid(ac,cd),r=mid(cd,db),m=mid(l,r);
        cubic(a,ac,l,m,depth+1);cubic(m,r,db,b,depth+1);
    }
    static int moveTo(const FT_Vector* p,void* user){
        auto& o=*static_cast<Outline*>(user);o.close();o.first=o.last=o.point(p);o.open=true;return o.tooLarge;
    }
    static int lineTo(const FT_Vector* p,void* user){auto& o=*static_cast<Outline*>(user);o.add(o.point(p));return o.tooLarge;}
    static int conicTo(const FT_Vector* c,const FT_Vector* p,void* user){
        auto& o=*static_cast<Outline*>(user);o.quad(o.last,o.point(c),o.point(p));return o.tooLarge;
    }
    static int cubicTo(const FT_Vector* c,const FT_Vector* d,const FT_Vector* p,void* user){
        auto& o=*static_cast<Outline*>(user);o.cubic(o.last,o.point(c),o.point(d),o.point(p));return o.tooLarge;
    }
};
struct Builder {
    MeshData mesh;
    double depth;
    double offsetX=0,offsetY=0;
    explicit Builder(double d):depth(d){}
    using Normal=std::array<float,3>;
    void vertex(Point p,double z,Normal n){
        mesh.vertices.insert(mesh.vertices.end(),{float(p.x+offsetX),float(p.y+offsetY),float(z),float(p.x),float(p.y)});
        mesh.normals.push_back(n);
    }
    void quad(Point a,Point b,Point c,Point d,double za,double zb,double zc,double zd,Normal n){
        if(mesh.normals.size()>=1000000)
            throw std::runtime_error("TRE loadText3D(): text mesh exceeds one million vertices.");
        auto i=std::uint32_t(mesh.normals.size());
        vertex(a,za,n);vertex(b,zb,n);vertex(c,zc,n);vertex(d,zd,n);
        mesh.indices.insert(mesh.indices.end(),{i,i+1,i+2,i,i+2,i+3});
    }
    // a -> b has the solid material on its left; outward normal is on its right.
    void wall(Point a,Point b){
        auto l=distance(a,b);
        if(l<=1e-10)return;
        quad(a,a,b,b,depth/2,-depth/2,-depth/2,depth/2,
             {float((b.y-a.y)/l),float((a.x-b.x)/l),0});
    }
    void strip(const Edge& l,const Edge& r,double lo,double hi){
        Point a{l.at(lo),lo},b{r.at(lo),lo},c{r.at(hi),hi},d{l.at(hi),hi};
        if(b.x-a.x+c.x-d.x<=1e-10)return;
        quad(a,b,c,d,depth/2,depth/2,depth/2,depth/2,{0,0,1});
        quad(d,c,b,a,-depth/2,-depth/2,-depth/2,-depth/2,{0,0,-1});
        wall(b,c);wall(d,a);
    }
    static bool active(const Edge& e,double y){return y>std::min(e.a.y,e.b.y)&&y<std::max(e.a.y,e.b.y);}
    static bool inside(int winding,bool odd){return odd?(std::abs(winding)%2!=0):winding!=0;}
    static bool filled(const std::vector<Edge>& edges,Point p,bool odd){
        int w=0;
        for(const auto& e:edges)
            if(active(e,p.y) && e.at(p.y)<p.x)w+=e.b.y>e.a.y?1:-1;
        return inside(w,odd);
    }
    void glyph(FT_Outline& ft,double inv){
        Outline outline;outline.inv=inv;
        FT_Outline_Funcs functions{Outline::moveTo,Outline::lineTo,Outline::conicTo,Outline::cubicTo,0,0};
        if(FT_Outline_Decompose(&ft,&functions,&outline))
            throw std::runtime_error("TRE loadText3D(): glyph outline is too complex or invalid.");
        outline.close();
        if(outline.tooLarge)throw std::runtime_error("TRE loadText3D(): glyph outline is too complex.");
        const auto& e=outline.edges;
        if(e.empty())return;
        std::vector<double> levels;levels.reserve(e.size()*2);
        for(const auto& edge:e){levels.push_back(edge.a.y);levels.push_back(edge.b.y);}
        // Crossings split the scan strips so the order of boundaries is fixed
        // inside each strip, including fonts with overlapping contours.
        for(size_t i=0;i<e.size();++i)for(size_t j=i+1;j<e.size();++j){
            const auto& a=e[i];const auto& b=e[j];
            double lo=std::max(std::min(a.a.y,a.b.y),std::min(b.a.y,b.b.y));
            double hi=std::min(std::max(a.a.y,a.b.y),std::max(b.a.y,b.b.y));
            if(hi-lo<=1e-10)continue;
            double x=a.at(lo)-b.at(lo),y=a.at(hi)-b.at(hi);
            if((x<0&&y>0)||(x>0&&y<0)){
                if(levels.size()>=32768)throw std::runtime_error("TRE loadText3D(): too many outline intersections.");
                levels.push_back(lo+(hi-lo)*x/(x-y));
            }
        }
        std::sort(levels.begin(),levels.end());
        levels.erase(std::unique(levels.begin(),levels.end(),[](double a,double b){return b-a<1e-10;}),levels.end());
        bool odd=(ft.flags&FT_OUTLINE_EVEN_ODD_FILL)!=0;
        std::vector<const Edge*> crossing;
        for(size_t k=1;k<levels.size();++k){
            double lo=levels[k-1],hi=levels[k],m=(lo+hi)*.5;
            if(hi-lo<1e-10)continue;
            crossing.clear();
            for(const auto& edge:e)if(active(edge,m))crossing.push_back(&edge);
            std::sort(crossing.begin(),crossing.end(),[m](const Edge* a,const Edge* b){return a->at(m)<b->at(m);});
            int w=0;const Edge* left=nullptr;
            for(size_t i=0;i<crossing.size();){
                auto edge=crossing[i];bool before=inside(w,odd);size_t j=i;
                do {w+=crossing[j]->b.y>crossing[j]->a.y?1:-1;++j;}
                while(j<crossing.size()&&std::abs(crossing[j]->at(m)-edge->at(m))<1e-10);
                bool after=inside(w,odd);
                if(!before&&after)left=edge;
                else if(before&&!after&&left){strip(*left,*edge,lo,hi);left=nullptr;}
                i=j;
            }
        }
        // Vertical/diagonal walls were emitted alongside scan strips. Actual
        // horizontal outline edges complete the closed front/back geometry.
        for(const auto& edge:e)if(std::abs(edge.a.y-edge.b.y)<1e-10){
            double lo=std::min(edge.a.x,edge.b.x),hi=std::max(edge.a.x,edge.b.x);
            std::vector<double> xs{lo,hi};double y=edge.a.y;
            for(const auto& other:e)if(other.a.y!=other.b.y&&
              y>=std::min(other.a.y,other.b.y)&&y<=std::max(other.a.y,other.b.y)){
                double x=other.at(y);if(x>lo&&x<hi)xs.push_back(x);
            }
            std::sort(xs.begin(),xs.end());
            for(size_t i=1;i<xs.size();++i){
                double x=(xs[i-1]+xs[i])*.5;
                constexpr double epsilon=1e-8;
                bool above=filled(e,{x,y+epsilon},odd),below=filled(e,{x,y-epsilon},odd);
                if(above&&!below)wall({xs[i-1],y},{xs[i],y});
                else if(below&&!above)wall({xs[i],y},{xs[i-1],y});
            }
        }
    }
    MeshData finish(){
        if(mesh.vertices.empty())throw std::invalid_argument("TRE loadText3D(): text has no visible outline.");
        double minX=mesh.vertices[0],maxX=minX,minY=mesh.vertices[1],maxY=minY;
        for(size_t i=0;i<mesh.vertices.size();i+=MeshData::stride){
            minX=std::min(minX,double(mesh.vertices[i]));maxX=std::max(maxX,double(mesh.vertices[i]));
            minY=std::min(minY,double(mesh.vertices[i+1]));maxY=std::max(maxY,double(mesh.vertices[i+1]));
        }
        for(size_t i=0;i<mesh.vertices.size();i+=MeshData::stride){
            mesh.vertices[i+3]=float((mesh.vertices[i]-minX)/std::max(1e-10,maxX-minX));
            mesh.vertices[i+4]=float((mesh.vertices[i+1]-minY)/std::max(1e-10,maxY-minY));
            mesh.vertices[i]-=float((minX+maxX)*.5);
            mesh.vertices[i+1]-=float((minY+maxY)*.5);
        }
        mesh.hasUV=true;
        return std::move(mesh);
    }
};
}
