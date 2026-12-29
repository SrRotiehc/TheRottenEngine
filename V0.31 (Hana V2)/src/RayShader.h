#pragma once
// Both renderers compile this same source. tools/ray_shader.py supplies
// the Vulkan prefix and builds RayQuery.spv. The GL path needs no compiler SDK.
namespace rayGpu {
inline constexpr char fragment[]=R"GLSL(#version 330 core
#ifdef TRE_VK
#extension GL_EXT_ray_query : require
layout(local_size_x=8,local_size_y=8) in;
layout(binding=0) uniform accelerationStructureEXT world;
layout(std430,binding=1) readonly buffer Triangles { vec4 rows[]; };
layout(std430,binding=2) writeonly buffer Output { uint pixels[]; };
layout(std430,binding=3) readonly buffer Lights { vec4 lampRows[]; };
layout(push_constant) uniform Push {
    vec4 eye, rightAxis, upAxis, forwardAxis, sun, clearColor, image;
};
#define origin eye.xyz
#define cameraRight rightAxis.xyz
#define cameraUp upAxis.xyz
#define cameraForward forwardAxis.xyz
#define halfHeight eye.w
#define nearDepth rightAxis.w
#define farDepth upAxis.w
#define light sun.xyz
#define background clearColor.xyz
#define imageSize image.xy
#define shadows (image.z>0.0)
#define bounces int(image.w)
vec4 field(int i,int j){return rows[i*8+j];}
#else
uniform sampler2D triangles,albedo0,albedo1,albedo2,albedo3;
uniform int count, endNode;
uniform vec2 imageSize;
uniform vec3 origin, cameraRight, cameraUp, cameraForward;
uniform float halfHeight, nearDepth, farDepth;
uniform vec3 light, background;
uniform vec4 lampRows[100];
uniform bool shadows,textureOutput;
uniform int bounces;
out vec4 rgba;
vec4 fetch(int k){return texelFetch(triangles,ivec2(k%1024,k/1024),0);}
vec4 field(int i,int j){return fetch(i*8+j);}
uniform vec4 alphaCuts;
vec4 diffuseSample(int i,int slot,vec2 uv){
    vec3 weights=vec3(1.0-uv.x-uv.y,uv);
    vec2 coord=vec2(dot(weights,vec3(field(i,0).w,field(i,1).w,field(i,2).w)),
                    dot(weights,vec3(field(i,3).w,field(i,4).w,field(i,5).w)));
    if(slot==1)return textureLod(albedo0,coord,0.0);
    if(slot==2)return textureLod(albedo1,coord,0.0);
    if(slot==3)return textureLod(albedo2,coord,0.0);
    return textureLod(albedo3,coord,0.0);
}
#endif

struct Hit {int index;float t;vec2 uv;};
Hit closest(vec3 o,vec3 d,float lo,float hi,bool shadow){
    Hit best=Hit(-1,hi,vec2(0));
    if(lo>=hi)return best;
#ifdef TRE_VK
    rayQueryEXT q;
    // Every triangle in this fast path is opaque and casts shadows.
    // Hardware can accept hits without returning each candidate to GLSL.
    uint mode=gl_RayFlagsNoOpaqueEXT;
    if(forwardAxis.w>0.5)
        mode=shadow?(gl_RayFlagsOpaqueEXT|gl_RayFlagsTerminateOnFirstHitEXT):gl_RayFlagsOpaqueEXT;
    rayQueryInitializeEXT(q,world,mode,255u,o,lo,d,hi);
    while(rayQueryProceedEXT(q)){
        if(rayQueryGetIntersectionTypeEXT(q,false)==gl_RayQueryCandidateIntersectionTriangleEXT){
            int id=rayQueryGetIntersectionPrimitiveIndexEXT(q,false)+rayQueryGetIntersectionInstanceCustomIndexEXT(q,false);
            vec4 flags=field(id,7);
            if(flags.w>0.0 && (!shadow || flags.y>0.5))rayQueryConfirmIntersectionEXT(q);
        }
    }
    if(rayQueryGetIntersectionTypeEXT(q,true)==gl_RayQueryCommittedIntersectionTriangleEXT){
        best.index=rayQueryGetIntersectionPrimitiveIndexEXT(q,true)+rayQueryGetIntersectionInstanceCustomIndexEXT(q,true);
        best.t=rayQueryGetIntersectionTEXT(q,true);
        best.uv=rayQueryGetIntersectionBarycentricsEXT(q,true);
    }
#else
    // Preorder BVH. A missed subtree jumps to its escape texel.
    vec3 inv=1.0/mix(d,vec3(1e-30),lessThan(abs(d),vec3(1e-30)));
    int node=count*8;
    while(node<endNode){
        vec4 a=fetch(node),b=fetch(node+1);
        vec3 s=(a.xyz-o)*inv,t=(b.xyz-o)*inv;
        vec3 nearT=min(s,t),farT=max(s,t);
        bool miss=max(max(nearT.x,nearT.y),max(nearT.z,lo))>
                  min(min(farT.x,farT.y),min(farT.z,best.t));
        node=(miss && a.w==0.0)?int(b.w):node+2;
        if(miss || a.w==0.0)continue;
        int first=int(a.w)-1;
        for(int i=first;i<first+int(b.w);++i){
            vec3 v=field(i,0).xyz,e1=field(i,1).xyz-v,e2=field(i,2).xyz-v;
            vec3 p=cross(d,e2);
            float det=dot(e1,p);
            if(abs(det)<1e-20)continue;
            vec3 r=o-v;
            float u=dot(r,p)/det;
            if(u<0.0 || u>1.0)continue;
            vec3 f=cross(r,e1);
            float w=dot(d,f)/det;
            if(w<0.0 || u+w>1.0)continue;
            float dist=dot(e2,f)/det;
            if(dist<lo || dist>=best.t)continue;
            vec4 flags=field(i,7);
            if(flags.w<=0.0 || (shadow && flags.y<0.5))continue;
            int slot=int(flags.x)/2;
            if(slot>0 && alphaCuts[slot-1]>0.0 &&
               diffuseSample(i,slot,vec2(u,w)).a<alphaCuts[slot-1])continue;
            best=Hit(i,dist,vec2(u,w));
            if(shadow && flags.w>=1.0)return best;
        }
    }
#endif
    return best;
}
float offsetAt(float t){return max(1e-5,abs(t)*1e-6);}
float visibility(vec3 p,float bias){
    float transmit=1.0;
    for(int k=0;k<8;++k){
        Hit h=closest(p,light,bias,farDepth,true);
        if(h.index<0)break;
        transmit*=1.0-field(h.index,7).w;
        if(transmit<0.001)return 0.0;
        bias=h.t+offsetAt(h.t);
    }
    return transmit;
}
float highlight(vec3 n,vec3 viewDir,vec3 dir){
    if(lampRows[2].w<=0.0)return 0.0;
    vec3 halfDir=viewDir+dir;
    halfDir*=inversesqrt(max(dot(halfDir,halfDir),1e-20));
    return lampRows[2].w*pow(max(0.0,dot(n,halfDir)),lampRows[3].x);
}
vec3 illuminate(vec3 p,vec3 n,vec3 viewDir,vec3 color,float sunlight){
    // Match the forward shader's linear albedo, hemispheric ambient and
    // emitter falloff. Convert hit coordinates back to the current eye.
    float gamma=lampRows[3].z;
    vec3 albedo=gamma==1.0?color:pow(color,vec3(gamma));
    vec3 rgb=albedo*mix(lampRows[2].rgb,lampRows[1].rgb,n.y*0.5+0.5);
    if(sunlight>0.0)rgb+=(albedo+vec3(highlight(n,viewDir,light)))*lampRows[0].rgb*sunlight;
    for(int i=0;i<int(lampRows[3].y);++i){
        vec4 pos=lampRows[4+3*i],power=lampRows[5+3*i],axis=lampRows[6+3*i];
        vec3 delta=pos.xyz-(p-origin);
        float d2=dot(delta,delta),w=1.0-d2*pos.w;
        if(w<=0.0)continue;
        vec3 dir=delta*inversesqrt(max(d2,1e-20));
        float lambert=dot(n,dir);
        if(lambert<=0.0)continue;
        float falloff=w*w;
        if(power.w>=-1.0)falloff*=smoothstep(power.w,axis.w,dot(-dir,axis.xyz));
        rgb+=(albedo+vec3(highlight(n,viewDir,dir)))*power.rgb*(lambert*falloff);
    }
    rgb=clamp(rgb*lampRows[1].w,0.0,1.0);
    return gamma==1.0?rgb:pow(rgb,vec3(1.0/gamma));
}
vec3 trace(vec3 o,vec3 d,float lo,float hi){
    // Follow transmitted layers front-to-back. Save reflected paths with
    // their energy and remaining depth. Limit total hits, including mirrors.
    vec3 origins[3],dirs[3];
    vec3 weights[3];
    int pending=0,depth=0;
    vec3 result=vec3(0);
    float weight=1.0;
    for(int stepIndex=0;stepIndex<24;++stepIndex){
        Hit h=closest(o,d,lo,hi,false);
        if(h.index<0){
            result+=weight*background;
            weight=0.0;
        }else{
            int i=h.index;
            vec3 p=o+d*h.t,v=field(i,0).xyz;
            vec3 g=normalize(cross(field(i,1).xyz-v,field(i,2).xyz-v));
            if(dot(g,d)>0.0)g=-g;
            vec3 n=field(i,3).xyz*(1.0-h.uv.x-h.uv.y)+field(i,4).xyz*h.uv.x+field(i,5).xyz*h.uv.y;
            n=length(n)>1e-8?normalize(n):g;
            if(dot(n,g)<0.0)n=-n;
            if(dot(n,d)>0.0)n=g;
            vec4 mat=field(i,6),flags=field(i,7);
#ifndef TRE_VK
            int slot=int(flags.x)/2;
            if(slot!=0){
                flags.x-=float(slot*2);
                mat.rgb*=diffuseSample(i,slot,h.uv).rgb;
            }
#endif
            float bias=offsetAt(h.t);
            vec3 direct=mat.rgb;
            if(flags.x>0.5 && lampRows[3].w>0.5){
                float diffuse=dot(g,light)>0.0?max(0.0,dot(n,light)):0.0;
                if(shadows && lampRows[0].w>0.0 && flags.z>0.5 && diffuse>0.0 && any(greaterThan(lampRows[0].rgb,vec3(0))))
                    diffuse*=mix(1.0,visibility(p+g*bias,bias),lampRows[0].w);
                direct=illuminate(p,n,-d,mat.rgb,diffuse);
            }
            float reflected=(depth<bounces && pending<3)?mat.a:0.0;
            result+=weight*flags.w*direct*(1.0-reflected);
            float transmission=weight*(1.0-flags.w);
            if(reflected>0.0){
                if(transmission>0.001){
                    origins[pending]=o+d*(h.t+bias);
                    dirs[pending]=d;
                    weights[pending++]=vec3(transmission,hi-h.t-bias,float(depth));
                }
                weight*=flags.w*reflected;
                vec3 r=reflect(d,n);
                d=normalize(dot(r,g)>0.0?r:reflect(d,g));
                o=p+g*bias;
                lo=bias;hi=farDepth;
                ++depth;
            }else{
                weight=transmission;
                lo=h.t+bias;
            }
        }
        if(weight<=0.001){
            if(pending==0)break;
            --pending;
            weight=weights[pending].x;
            hi=weights[pending].y;
            lo=0.0;o=origins[pending];d=dirs[pending];
            depth=int(weights[pending].z);
        }
    }
    return result+weight*background;
}
void main(){
#ifdef TRE_VK
    uvec2 pixel=gl_GlobalInvocationID.xy;
    if(any(greaterThanEqual(pixel,uvec2(imageSize))))return;
    vec2 q=(2.0*(vec2(pixel)+0.5)/imageSize-1.0)*halfHeight;
    q.y=-q.y;
#else
    vec2 q=(2.0*gl_FragCoord.xy/imageSize-1.0)*halfHeight;
    if(textureOutput)q.y=-q.y;
#endif
    q.x*=imageSize.x/imageSize.y;
    vec3 d=normalize(cameraForward+q.x*cameraRight+q.y*cameraUp);
    float axial=dot(cameraForward,d);
    vec4 color=vec4(clamp(trace(origin,d,nearDepth/axial,farDepth/axial),0.0,1.0),1.0);
#ifdef TRE_VK
    pixels[pixel.y*uint(imageSize.x)+pixel.x]=packUnorm4x8(color);
#else
    rgba=color;
#endif
}
)GLSL";
}
