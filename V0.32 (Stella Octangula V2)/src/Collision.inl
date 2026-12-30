// World-space support and narrow phase for capsules and finite cones.
// Included inside physics.cpp's anonymous namespace.
double radiusOf(const Shape& s) { return s.body->sphere?s.extent[0]:std::max(s.half[0],s.half[2]); }
Vec spine(const Shape& s) {
    return s.body->capsule?s.axis[1]*std::max(0.,s.half[1]-radiusOf(s)):Vec{};
}
Vec closestOn(Vec p,Vec center,Vec half) {
    double h=dot(half,half);
    return h>1e-24 ? center+half*std::clamp(dot(p-center,half)/h,-1.,1.) : center;
}
// Distance between two finite spines, including the parallel case.
bool rounded(const Shape& a,const Shape& b,Contact& c) {
    auto u=spine(a),v=spine(b),w=a.center-b.center;
    double uu=dot(u,u),vv=dot(v,v),uv=dot(u,v),det=uu*vv-uv*uv;
    double t=det>1e-14*uu*vv?std::clamp((uv*dot(v,w)-vv*dot(u,w))/det,-1.,1.):0;
    auto q=closestOn(a.center+u*t,b.center,v);
    auto p=closestOn(q,a.center,u);
    q=closestOn(p,b.center,v);
    Vec d=q-p;
    double dist=length(d),gap=radiusOf(a)+radiusOf(b)-dist;
    c={dist>1e-12?d*(1/dist):a.axis[0],gap};
    return gap>=-eps;
}
bool capsuleBox(const Shape& a,const Shape& b,Contact& c) {
    // Squared distance to a box is piecewise quadratic. Split at its faces.
    Vec u=spine(a),p{},v{};
    double knots[8]={-1,1}; int n=2;
    for(int i=0;i<3;i++){
        p[i]=dot(a.center-b.center,b.axis[i]);
        v[i]=dot(u,b.axis[i]);
        if(std::abs(v[i])<1e-14) continue;
        for(double side:{-1.,1.}){
            double x=(side*b.half[i]-p[i])/v[i];
            if(x>-1 && x<1) knots[n++]=x;
        }
    }
    std::sort(knots,knots+n);
    double best=INFINITY,t=0;
    for(int j=1;j<n;j++){
        double lo=knots[j-1],hi=knots[j],mid=(lo+hi)*.5,A=0,B=0;
        for(int i=0;i<3;i++){
            double x=p[i]+v[i]*mid;
            if(std::abs(x)<=b.half[i]) continue;
            A+=v[i]*v[i];
            B+=v[i]*(p[i]-std::copysign(b.half[i],x));
        }
        double x=A>0?std::clamp(-B/A,lo,hi):mid,d=0;
        for(int i=0;i<3;i++){
            double e=std::max(0.,std::abs(p[i]+x*v[i])-b.half[i]);
            d+=e*e;
        }
        if(d<best){best=d;t=x;}
    }
    if(best>1e-20){
        Shape tip=a; tip.center=a.center+u*t; tip.extent.fill(radiusOf(a));
        return sphereBox(tip,b,c);
    }
    // The axis intersects the box. Use the shallowest exit over the
    // separating axes of the box swept by the spine.
    c.depth=INFINITY;
    auto test=[&](Vec axis){
        double l=length(axis);
        if(l<eps)return;
        axis=axis*(1/l);
        double k=dot(b.center-a.center,axis);
        double d=radiusOf(a)+std::abs(dot(u,axis))+projection(b,axis)-std::abs(k);
        if(d<c.depth)c={axis*(k<0?-1.:1.),d};
    };
    for(auto axis:b.axis){test(axis);test(cross(axis,u));}
    return true;
}
bool allowed(const Body& a,const Body& b){
    return (a.mask&b.layer) && (b.mask&a.layer);
}
