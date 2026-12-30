// Continuous translation of fast primitives against fixed geometry.
// Preserve the normal contact solver (including its friction and spin):
// bring the moving body to the earliest touching time, then resolve as usual.
static double sweepFraction(const Shape& a,const Shape& b,Vec travel,double limit) {
    const int dims=a.body->planar?2:3;
    Vec delta=a.center-b.center;
    for(int i=0;i<dims;++i){
        double reach=a.extent[i]+b.extent[i];
        if(std::min(delta[i],delta[i]+travel[i]*limit)>reach ||
           std::max(delta[i],delta[i]+travel[i]*limit)<-reach)return limit;
    }
    ++collisionChecks;
    if(a.body->sphere || b.body->sphere){
        // Distance to the closest feature changes at face/edge/corner
        // boundaries. Advance on its supporting plane, never an expanded AABB.
        const Shape& box=a.body->sphere?b:a;
        double radius=(a.body->sphere?a.extent[0]:0)+(b.body->sphere?b.extent[0]:0);
        double t=0;
        for(int iteration=0;iteration<32;++iteration){
            Vec p=delta+travel*t, n=p;
            if(!box.body->sphere)for(int i=0;i<dims;++i){
                n=n-box.axis[i]*std::clamp(dot(p,box.axis[i]),-box.half[i],box.half[i]);
            }
            if(dims==2)n[2]=0;
            double distance=length(n), approach=-dot(n,travel);
            if(approach<=0 || distance<radius-eps)return limit;
            if(distance-radius<=eps*.25)return t;
            t+=(distance-radius)*distance/approach;
            if(t>=limit)return limit;
        }
        return limit;
    }
    double first=-INFINITY,last=limit;
    auto axis=[&](Vec n){
        if(dot(n,n)<1e-18)return true;
        double r=projection(a,n)+projection(b,n),d=dot(delta,n),v=dot(travel,n);
        if(std::abs(v)<1e-15)return std::abs(d)<=r;
        double lo=(-r-d)/v,hi=(r-d)/v;
        first=std::max(first,std::min(lo,hi));
        last=std::min(last,std::max(lo,hi));
        return first<=last;
    };
    for(int i=0;i<dims;++i){
        if(!axis(a.axis[i])||!axis(b.axis[i]))return limit;
        if(dims==3)for(auto v:b.axis)if(!axis(cross(a.axis[i],v)))return limit;
    }
    return first>=-1e-12?std::max(0.,first):limit;
}
static Vec continuousTravel(const Shape& a,const std::vector<Shape>& shapes,Vec motion){
    double speed=length(motion);
    if(speed<eps)return motion;
    double fraction=1;
    for(auto& b:shapes){
        auto& obstacle=*b.body;
        if(obstacle.type!=Type::Static || !obstacle.collision || obstacle.sensor ||
           obstacle.mesh || obstacle.capsule || !allowed(*a.body,obstacle))continue;
        fraction=sweepFraction(a,b,motion,fraction);
    }
    // A tiny contact skin avoids losing touching pairs to roundoff.
    return motion*std::min(1.,fraction+eps*.5/speed);
}
