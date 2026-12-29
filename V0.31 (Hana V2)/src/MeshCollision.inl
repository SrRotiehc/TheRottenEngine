// Included in blue::physics. Shared, immutable object-space geometry. Nodes
// are in preorder, with an escape index so queries need no stack or heap.
struct TriangleMesh {
    using Face=std::array<std::uint32_t,3>;
    struct Node {
        Vec low{},high{};
        std::size_t first=0,count=0,escape=0;
    };
    std::vector<std::array<float,3>> vertices;
    std::vector<Face> faces;
    std::vector<Node> nodes;
    Bounds bounds;

    void split(std::size_t first,std::size_t end){
        Node node;
        node.low.fill(INFINITY);
        node.high.fill(-INFINITY);
        for(auto i=first;i<end;++i)for(auto index:faces[i]){
            const auto& v=vertices[index];
            for(int k=0;k<3;++k){
                node.low[k]=std::min(node.low[k],double(v[k]));
                node.high[k]=std::max(node.high[k],double(v[k]));
            }
        }
        const auto index=nodes.size();
        nodes.push_back(node);
        if(end-first<=6){
            nodes[index].first=first;
            nodes[index].count=end-first;
        }else{
            auto size=node.high-node.low;
            const int axis=int(std::max_element(size.begin(),size.end())-size.begin());
            const auto middle=first+(end-first)/2;
            auto sum=[&](const Face& f){
                return double(vertices[f[0]][axis])+vertices[f[1]][axis]+vertices[f[2]][axis];
            };
            std::nth_element(faces.begin()+first,faces.begin()+middle,faces.begin()+end,
                             [&](const Face& a,const Face& b){return sum(a)<sum(b);});
            split(first,middle);
            split(middle,end);
        }
        nodes[index].escape=nodes.size();
    }
    template<class Accept,class Visit>
    bool visit(Accept accept,Visit test) const {
        for(std::size_t i=0;i<nodes.size();){
            const auto& n=nodes[i];
            if(!accept(n)){i=n.escape;continue;}
            for(auto j=n.first;j<n.first+n.count;++j)if(test(faces[j]))return true;
            ++i;
        }
        return false;
    }
    Vec vertex(std::uint32_t index) const {
        const auto& v=vertices[index];
        return {v[0],v[1],v[2]};
    }
};

MeshCollider buildCollider(const std::vector<float>& vertices,std::size_t stride,
                           const std::vector<std::uint32_t>& indices){
    if(stride<3 || vertices.empty() || vertices.size()%stride || indices.empty() || indices.size()%3)
        throw std::invalid_argument("TRE mesh collider needs indexed XYZ triangles.");
    auto mesh=std::make_shared<TriangleMesh>();
    mesh->vertices.reserve(vertices.size()/stride);
    for(std::size_t i=0;i<vertices.size();i+=stride){
        checked({vertices[i],vertices[i+1],vertices[i+2]});
        mesh->vertices.push_back({vertices[i],vertices[i+1],vertices[i+2]});
    }
    mesh->faces.reserve(indices.size()/3);
    for(std::size_t i=0;i<indices.size();i+=3){
        TriangleMesh::Face f{indices[i],indices[i+1],indices[i+2]};
        for(auto index:f)if(index>=mesh->vertices.size())
            throw std::invalid_argument("TRE mesh collider index outside the vertex buffer.");
        const auto a=mesh->vertex(f[0]),b=mesh->vertex(f[1]),c=mesh->vertex(f[2]);
        auto n=cross(b-a,c-a);
        if(dot(n,n)>0)mesh->faces.push_back(f);
    }
    if(!mesh->faces.empty()){
        mesh->split(0,mesh->faces.size());
        const auto& root=mesh->nodes.front();
        mesh->bounds={(root.low+root.high)*.5,root.high-root.low};
    }else mesh->bounds=Bounds::fromVertices(vertices.data(),vertices.size()/stride,stride);
    return mesh;
}

void Body::useMesh(MeshCollider geometry,bool allowEmpty){
    if(!geometry || (!allowEmpty && geometry->faces.empty()))
        throw std::invalid_argument("TRE mesh collider requires a non-degenerate triangle.");
    local=geometry->bounds;
    mesh=std::move(geometry);
    sphere=capsule=false;
}

namespace {
using Triangle=std::array<Vec,3>;

Vec meshLocal(const Shape& s,Vec p){
    Vec local=s.body->local.center;
    for(int i=0;i<3;++i)local[i]+=dot(p-s.center,s.axis[i])/s.body->transform.scale[i];
    return local;
}
Vec meshWorld(const Shape& s,Vec v){
    Vec p=s.center;
    for(int k=0;k<3;++k)p=p+s.axis[k]*((v[k]-s.body->local.center[k])*s.body->transform.scale[k]);
    return p;
}
// Project a conservative query box to object space. Distances, normals and
// penetration are evaluated in world space to preserve nonuniform scaling.
template<class Visit>
bool visitTriangles(const Shape& s,Vec center,Vec extent,Visit test){
    const auto& m=*s.body->mesh;
    const auto local=meshLocal(s,center);
    Vec radius{};
    for(int k=0;k<3;++k){
        double d=eps;
        for(int j=0;j<3;++j)d+=std::abs(s.axis[k][j])*extent[j];
        radius[k]=d/s.body->transform.scale[k];
    }
    return m.visit([&](const TriangleMesh::Node& n){
        for(int i=0;i<3;++i)if(local[i]+radius[i]<n.low[i] || local[i]-radius[i]>n.high[i])return false;
        return true;
    },[&](const TriangleMesh::Face& f){
        Triangle t;
        for(int j=0;j<3;++j)t[j]=meshWorld(s,m.vertex(f[j]));
        return test(t);
    });
}

double meshRay(const Shape& s,Vec origin,Vec direction,double limit){
    const auto& m=*s.body->mesh;
    const auto p=meshLocal(s,origin);
    Vec v{};
    // Keep the world ray parameter even under nonuniform scale.
    for(int i=0;i<3;++i)v[i]=dot(direction,s.axis[i])/s.body->transform.scale[i];
    double best=limit;
    bool hit=false;
    m.visit([&](const TriangleMesh::Node& n){
        double lo=0,hi=best;
        for(int i=0;i<3;++i){
            const double pad=eps/s.body->transform.scale[i];
            double a=n.low[i]-pad-p[i],b=n.high[i]+pad-p[i];
            if(v[i]==0){if(a>0 || b<0)return false;continue;}
            a/=v[i];b/=v[i];
            lo=std::max(lo,std::min(a,b));hi=std::min(hi,std::max(a,b));
            if(lo>hi)return false;
        }
        return true;
    },[&](const TriangleMesh::Face& f){
        const auto a=m.vertex(f[0]),u=m.vertex(f[1])-a,w=m.vertex(f[2])-a;
        Vec h=cross(v,w),o=p-a;
        double det=dot(u,h);
        const auto normal=cross(u,w);
        if(std::abs(det)<=1e-14*length(normal)*length(v)){
            // Coplanar ray: clip against the three in-plane half spaces.
            if(std::abs(dot(o,normal))>1e-12*length(normal))return false;
            double lo=0,hi=best;
            for(int i=0;i<3;++i){
                auto start=m.vertex(f[i]);
                auto side=cross(normal,m.vertex(f[(i+1)%3])-start);
                const double offset=dot(p-start,side),rate=dot(v,side);
                if(rate>0)lo=std::max(lo,-offset/rate);
                else if(rate<0)hi=std::min(hi,-offset/rate);
                else if(offset<0)return false;
                if(lo>hi)return false;
            }
            hit=true;best=lo;
            return best==0;
        }
        const auto q=cross(o,u);
        const double x=dot(o,h)/det,y=dot(v,q)/det,d=dot(w,q)/det;
        if(x>=-1e-10 && y>=-1e-10 && x+y<=1+1e-10 && d>=-1e-10 && d<=best){
            best=std::max(0.,d);hit=true;
        }
        return best==0 && hit;
    });
    return hit?best:-1.;
}

// Closest points of a segment (or a sphere center) and a triangle. The
// minimum is on a face, at an endpoint or on one of the three edge pairs.
struct TriangleDistance {
    Vec onSegment{},onFace{};
    double squared=INFINITY;
    void consider(Vec p,Vec q){
        const auto d=q-p;
        if(dot(d,d)<squared){squared=dot(d,d);onSegment=p;onFace=q;}
    }
    void segment(Vec a,Vec b,const Triangle& t,Vec unit){
        const Vec u=b-a;
        const double uu=dot(u,u);
        const double da=dot(a-t[0],unit),db=dot(b-t[0],unit);
        auto face=[&](Vec p,double d){
            auto q=p-unit*d;
            for(int i=0;i<3;++i){
                const auto e=t[(i+1)%3]-t[i];
                if(dot(cross(e,q-t[i]),unit)<-1e-12*length(e))return;
            }
            consider(p,q);
        };
        face(a,da);
        if(uu>0){
            face(b,db);
            if((da<0 && db>0) || (da>0 && db<0))face(a+u*(da/(da-db)),0);
        }
        for(int i=0;i<3;++i){
            const Vec p=t[i],v=t[(i+1)%3]-p,w=a-p;
            double vv=dot(v,v),uv=dot(u,v),uw=dot(u,w),vw=dot(v,w);
            if(vv==0)continue;
            double det=uu*vv-uv*uv;
            double s=det>1e-14*uu*vv?std::clamp((uv*vw-vv*uw)/det,0.,1.):0.;
            double k=std::clamp((uv*s+vw)/vv,0.,1.);
            if(uu>0)s=std::clamp((uv*k-uw)/uu,0.,1.);
            consider(a+u*s,p+v*k);
        }
    }
};

bool roundedTriangle(const Shape& s,const Triangle& t,Vec normal,Contact& c){
    const Vec axis=spine(s);
    const double radius=radiusOf(s);
    TriangleDistance nearest;
    nearest.segment(s.center-axis,s.center+axis,t,normal);
    if(nearest.squared>(radius+eps)*(radius+eps))return false;
    const double d=std::sqrt(nearest.squared);
    if(d>1e-12)c={(nearest.onFace-nearest.onSegment)*(1/d),radius-d};
    else{
        double side=dot(t[0]-s.center,normal);
        if(side<0 || (side==0 && dot(s.body->solverVelocity(),normal)<0))normal=normal*(-1.);
        c={normal,radius+std::abs(dot(axis,normal))-std::abs(side)};
    }
    c.point=nearest.onFace;
    return true;
}

// SAT for an oriented box or another triangle against a triangle. Relative
// coordinates keep projections small even for distant models. A triangle has
// zero thickness, so use the distance to separate the intervals, not their
// intersection length.
bool polygonTriangle(const Shape& a,const Shape& b,const Triangle* face,const Triangle& t,
                     Vec normal,Contact& c){
    c.depth=INFINITY;
    auto test=[&](Vec n){
        const double l=length(n);
        if(l==0)return true;
        n=n*(1/l);
        auto span=[&](const Triangle& triangle){
            double u=dot(triangle[0]-a.center,n),v=dot(triangle[1]-a.center,n),w=dot(triangle[2]-a.center,n);
            return std::pair<double,double>{std::min({u,v,w}),std::max({u,v,w})};
        };
        const auto right=span(t);
        double lo,hi;
        if(face){
            const auto left=span(*face);
            lo=left.first;hi=left.second;
        }else{hi=projection(a,n);lo=-hi;}
        double positive=hi-right.first,negative=right.second-lo;
        double depth=std::min(positive,negative);
        if(depth < -eps)return false;
        if(depth<c.depth-1e-12){
            bool reverse=negative<positive;
            if(std::abs(negative-positive)<1e-12)reverse=dot(b.center-a.center,n)<0;
            c={reverse?n*(-1.):n,depth};
        }
        return true;
    };
    if(!test(normal))return false;
    auto edges=a.axis;
    if(face){
        for(int i=0;i<3;++i)edges[i]=(*face)[(i+1)%3]-(*face)[i];
        auto other=cross(edges[0],edges[1]);
        if(!test(other))return false;
        // Coplanar triangles also need separating axes in their plane.
        if(length(cross(normal,other))<=1e-10*length(other)){
            for(int i=0;i<3;++i)
                if(!test(cross(normal,edges[i])) || !test(cross(normal,t[(i+1)%3]-t[i])))return false;
        }
    }else for(auto axis:edges)if(!test(axis))return false;
    for(auto axis:edges)for(int i=0;i<3;++i){
        const Vec edge=t[(i+1)%3]-t[i],n=cross(axis,edge);
        if(dot(n,n)>1e-24*dot(axis,axis)*dot(edge,edge) && !test(n))return false;
    }
    TriangleDistance nearest;
    if(face){
        for(int i=0;i<3;++i)nearest.segment((*face)[i],(*face)[(i+1)%3],t,normal);
        auto other=cross(edges[0],edges[1]);
        if(length(other)>0){
            other=other*(1/length(other));
            for(int i=0;i<3;++i)nearest.segment(t[i],t[(i+1)%3],*face,other);
        }
    }else nearest.segment(a.center,a.center,t,normal);
    c.point=nearest.onFace;
    return true;
}

bool meshContact(const Shape& first,const Shape& second,Contact& result,
                 bool any=false,const Vec* down=nullptr){
    // Always test the primitive against a mesh. For two meshes, traverse
    // the smaller one first and prune the second BVH per candidate triangle.
    const bool flip=!second.body->mesh || (first.body->mesh &&
        first.body->mesh->faces.size()>second.body->mesh->faces.size());
    const auto& a=flip?second:first;
    const auto& b=flip?first:second;
    bool hit=false;
    auto check=[&](const Triangle* face,Vec center,Vec extent){
        return visitTriangles(b,center,extent,[&](const Triangle& t){
            const auto n=cross(t[1]-t[0],t[2]-t[0]);
            const double l=length(n);
            if(!(l>0))return false;
            const auto unit=n*(1/l);
            Contact candidate;
            if(a.body->sphere || a.body->capsule){
                if(!roundedTriangle(a,t,unit,candidate))return false;
            }else if(!polygonTriangle(a,b,face,t,unit,candidate))return false;
            if(flip)candidate.normal=candidate.normal*(-1.);
            // A wall and a floor can belong to the same model. A deeper
            // wall contact must not hide a valid support from isGrounded().
            if(down && (dot(candidate.normal,*down)<first.body->slopeCos ||
               dot(first.body->solverVelocity()-second.body->solverVelocity(),candidate.normal)<-eps))
                return false;
            if(!hit || candidate.depth>result.depth+1e-10){
                result=candidate;
                result.surfaceTop=std::max({t[0][1],t[1][1],t[2][1]});
                hit=true;
            }
            return any;
        });
    };
    if(!a.body->mesh)check(nullptr,a.center,a.extent);
    else visitTriangles(a,b.center,b.extent,[&](const Triangle& t){
        Vec low=t[0],high=t[0];
        for(int i=0;i<3;++i){
            low[i]=std::min({low[i],t[1][i],t[2][i]});
            high[i]=std::max({high[i],t[1][i],t[2][i]});
        }
        return check(&t,(low+high)*.5,(high-low)*.5);
    });
    return hit;
}
} // namespace
