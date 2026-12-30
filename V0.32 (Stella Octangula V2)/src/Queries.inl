// Directions are normalized once by the caller. A ray starting inside hits at zero.
double rayHit(const Shape& s,Vec origin,Vec dir,double limit){
    if(s.body->mesh)return meshRay(s,origin,dir,limit);
    Vec o=origin-s.center;
    if(!s.body->sphere && !s.body->capsule){
        double lo=0,hi=limit;
        for(int i=0;i<3;i++){
            double p=dot(o,s.axis[i]),v=dot(dir,s.axis[i]),r=s.half[i];
            if(std::abs(v)<1e-14){if(std::abs(p)>r)return -1;continue;}
            double a=(-r-p)/v,b=(r-p)/v;
            lo=std::max(lo,std::min(a,b));hi=std::min(hi,std::max(a,b));
            if(hi<lo)return -1;
        }
        return lo;
    }
    Vec u=spine(s);
    double r=radiusOf(s),best=INFINITY;
    if(length(origin-closestOn(origin,s.center,u))<=r)return 0;
    auto solve=[&](Vec p,Vec v,bool cylinder){
        // Compare the perpendicular offset to the radius. B²-AC loses
        // the radius entirely for small targets far from the ray origin.
        const double A=dot(v,v);
        if(A<1e-16)return;
        const Vec perpendicular=cross(p,v);
        const double rr=A*r*r, D=rr-dot(perpendicular,perpendicular);
        if(D < -8*std::numeric_limits<double>::epsilon()*rr)return;
        double t=(-dot(p,v)-std::sqrt(std::max(0.,D)))/A;
        // The spherical caps cover the seam. Extending the cylinder by a
        // fixed world-space epsilon can produce an early hit on tiny caps.
        if(t>=0 && (!cylinder || std::abs(dot(o+dir*t,s.axis[1]))<=length(u)))best=std::min(best,t);
    };
    solve(o-u,dir,false);
    if(u!=Vec{}){
        solve(o+u,dir,false);
        auto a=s.axis[1];
        solve(o-a*dot(o,a),dir-a*dot(dir,a),true);
    }
    return best<=limit?best:-1;
}

// GJK intersection with an analytic support mapping for the finite cone.
// Its angle is the half-angle in degrees, distance is the axial length.
static bool conePrimitive(const Shape& shape,Vec tip,Vec dir,double angle,double distance,const Triangle* triangle){
    double r=std::tan(angle*3.14159265358979323846/180.)*distance;
    auto support=[&](Vec n){
        Vec q=shape.center-tip;
        if(triangle){
            q=(*triangle)[0]-tip;
            for(int i=1;i<3;++i){
                auto p=(*triangle)[i]-tip;
                if(dot(n,p)>dot(n,q))q=p;
            }
        }else if(shape.body->sphere || shape.body->capsule){
            Vec h=spine(shape);
            q=q+h*(dot(n,h)<0?-1.:1.)+n*(radiusOf(shape)/length(n));
        } else for(int i=0;i<3;i++)
            q=q+shape.axis[i]*std::copysign(shape.half[i],dot(n,shape.axis[i]));
        Vec radial=n-dir*dot(n,dir);
        double l=length(radial);
        Vec base=dir*distance;
        if(l>1e-15)base=base-radial*(r/l);
        return dot(base,n)<0?q-base:q;
    };
    Vec simplex[4],d=dir;
    int count=0;
    for(int iteration=0;iteration<48;++iteration){
        double l=length(d);
        if(l<1e-12)return true;
        d=d*(1/l);
        Vec a=support(d);
        if(dot(a,d)<-eps)return false;
        Vec ao=a*(-1);
        if(!count){simplex[0]=a;count=1;d=ao;continue;}
        auto line=[&](Vec b){
            Vec ab=b-a;
            if(dot(ab,ao)<=0){simplex[0]=a;count=1;d=ao;}
            else {simplex[0]=b;simplex[1]=a;count=2;d=cross(cross(ab,ao),ab);}
        };
        auto triangle=[&](Vec b,Vec c){
            Vec ab=b-a,ac=c-a,normal=cross(ab,ac);
            if(dot(cross(normal,ac),ao)>0){
                if(dot(ac,ao)>0)line(c);else line(b);
            } else if(dot(cross(ab,normal),ao)>0)line(b);
            else {
                if(dot(normal,ao)<0){std::swap(b,c);normal=normal*(-1);}
                simplex[0]=c;simplex[1]=b;simplex[2]=a;count=3;d=normal;
            }
        };
        if(count==1)line(simplex[0]);
        else if(count==2)triangle(simplex[1],simplex[0]);
        else {
            bool outside=false;
            for(int j=0;j<3;++j){
                Vec b=simplex[j],c=simplex[(j+1)%3],e=simplex[(j+2)%3];
                Vec n=cross(b-a,c-a);
                if(dot(n,e-a)>0)n=n*(-1);
                if(dot(n,ao)>0){triangle(b,c);outside=true;break;}
            }
            if(!outside)return true;
        }
    }
    return false;
}

bool coneHit(const Shape& shape,Vec tip,Vec dir,double angle,double distance){
    if(!shape.body->mesh)return conePrimitive(shape,tip,dir,angle,distance,nullptr);
    const double radius=std::tan(angle*3.14159265358979323846/180.)*distance;
    Vec half=dir*(distance*.5),extent;
    for(int i=0;i<3;++i)extent[i]=std::abs(half[i])+radius;
    return visitTriangles(shape,tip+half,extent,[&](const Triangle& t){
        return conePrimitive(shape,tip,dir,angle,distance,&t);
    });
}
