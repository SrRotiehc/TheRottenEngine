#pragma once
// Spatial and temporal reconstruction. Per-window history lives in Display.
namespace reconstruction {
inline GLuint program=0,linearSampler=0;
inline int presentationFilter=0;
inline float presentationSharpness=0.25f;

constexpr const char* vertex=R"GLSL(#version 330 core
out vec2 uv;
void main(){
    vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    uv=p;
    gl_Position=vec4(p*2.0-1.0,0.0,1.0);
}
)GLSL";
constexpr const char* fragment=R"GLSL(#version 330 core
uniform sampler2D aImage;
uniform sampler2D bImage;
uniform sampler2D flowMap;
uniform sampler2D previousMotion,currentMotion;
uniform sampler2D historyImage;
uniform float historyWeight;
uniform float vectorScale;
uniform vec2 sourceSize;
uniform int operation;
uniform float sharpness;
uniform float timeFraction;
uniform int opaqueSource;
uniform vec2 motion;
in vec2 uv;
out vec4 color;

vec4 premult(vec4 c){return vec4(c.rgb*c.a,c.a);}
vec4 samplePixel(sampler2D s,vec2 xy){
    ivec2 p=ivec2(clamp(xy,vec2(0),sourceSize-1.0));
    vec4 value=texelFetch(s,p,0);
    if(opaqueSource!=0)value.a=1.0;
    return premult(value);
}
vec4 bilinear(sampler2D s,vec2 pos){
    // Completed scene targets carry composited RGB. The sampler can
    // interpolate in hardware. RGBA assets still require premultiplication.
    if(opaqueSource!=0)return vec4(textureLod(s,(pos+.5)/sourceSize,0.0).rgb,1.0);
    vec2 i=floor(pos), f=fract(pos);
    vec4 a=samplePixel(s,i),b=samplePixel(s,i+vec2(1,0));
    vec4 c=samplePixel(s,i+vec2(0,1)),d=samplePixel(s,i+vec2(1,1));
    return mix(mix(a,b,f.x),mix(c,d,f.x),f.y);
}
float contrast(vec4 a,vec4 b){
    vec4 d=abs(a-b);
    return dot(d.rgb,vec3(.2126,.7152,.0722))+d.a;
}
vec4 spatial(vec2 pos){
    vec2 i=floor(pos), f=fract(pos);
    vec4 a=samplePixel(aImage,i),b=samplePixel(aImage,i+vec2(1,0));
    vec4 c=samplePixel(aImage,i+vec2(0,1)),d=samplePixel(aImage,i+vec2(1,1));
    float horizontal=max(contrast(a,b),contrast(c,d));
    float vertical=max(contrast(a,c),contrast(b,d));
    // Preserve the high-frequency direction across an edge; interpolate along it.
    vec2 edge=vec2(horizontal,vertical);
    vec2 strength=clamp(edge*3.0,0.0,1.0);
    vec2 axis=strength*clamp(vec2(horizontal-vertical,vertical-horizontal)*3.0,0.0,1.0);
    vec2 s=mix(f,smoothstep(vec2(.22),vec2(.78),f),axis);
    vec4 result=mix(mix(a,b,s.x),mix(c,d,s.x),s.y);
    // Alpha is filtered independently by the same positive weights, not sharpened.
    // RGB is sharpened in premultiplied space and bounded by nearby samples.
    if(operation==3){
        // Four taps only. Favor the diagonal whose opposite corners agree.
        // Positive weights preserve alpha and cannot create a color halo.
        float ad=contrast(a,d), bc=contrast(b,c);
        float amount=clamp((ad-bc)*2.0,-1.0,1.0)*(0.45+0.45*sharpness)*16.0*s.x*s.y*(1.0-s.x)*(1.0-s.y);
        vec4 weights=vec4((1.0-s.x)*(1.0-s.y),s.x*(1.0-s.y),(1.0-s.x)*s.y,s.x*s.y);
        weights*=vec4(1.0-amount,1.0+amount,1.0+amount,1.0-amount);
        return (a*weights.x+b*weights.y+c*weights.z+d*weights.w)/max(dot(weights,vec4(1)),0.000001);
    }
    if(sharpness==0.0)return result;
    vec4 l0=samplePixel(aImage,i+vec2(-1,0)),l1=samplePixel(aImage,i+vec2(-1,1));
    vec4 r0=samplePixel(aImage,i+vec2(2,0)),r1=samplePixel(aImage,i+vec2(2,1));
    vec4 t0=samplePixel(aImage,i+vec2(0,-1)),t1=samplePixel(aImage,i+vec2(1,-1));
    vec4 u0=samplePixel(aImage,i+vec2(0,2)),u1=samplePixel(aImage,i+vec2(1,2));
    vec4 neighborhood=(mix(mix(l0,a,f.x),mix(l1,c,f.x),f.y)+
                       mix(mix(b,r0,f.x),mix(d,r1,f.x),f.y)+
                       mix(mix(t0,t1,f.x),mix(a,b,f.x),f.y)+
                       mix(mix(c,d,f.x),mix(u0,u1,f.x),f.y))*.25;
    vec3 lo=min(min(a.rgb,b.rgb),min(c.rgb,d.rgb));
    vec3 hi=max(max(a.rgb,b.rgb),max(c.rgb,d.rgb));
    result.rgb=clamp(result.rgb+sharpness*(result.rgb-neighborhood.rgb),lo,hi);
    result.rgb=min(result.rgb,vec3(result.a));
    return result;
}
bool inside(vec2 p){return all(greaterThanEqual(p,vec2(-.5)))&&all(lessThanEqual(p,sourceSize-.5));}
float distanceRGBA(vec4 a,vec4 b){
    vec4 d=abs(a-b);
    return max(max(d.r,d.g),max(d.b,d.a));
}
vec4 vectors(vec2 p){
    ivec2 q=clamp(ivec2(floor((p+.5)/6.0)),ivec2(0),textureSize(flowMap,0)-1);
    return (floor(texelFetch(flowMap,q,0)*255.0+.5)-128.0)*vectorScale;
}
// Try each direction independently. A motion boundary often has only one
// usable endpoint. Unreliable matches fall back to the current real sample.
void candidate(vec2 pos,vec2 v,inout float best,inout vec4 result){
    if(all(equal(v,vec2(0))))return;
    vec2 p=pos-v*timeFraction, q=pos+v*(1.0-timeFraction);
    if(!inside(p)||!inside(q))return;
    vec4 a=bilinear(aImage,p),b=bilinear(bImage,q);
    float cost=distanceRGBA(a,b);
    if(cost>=best)return;
    vec4 f=vectors(p),g=vectors(q);
    float mismatch=min(length(f.xy-v),length(g.zw+v));
    cost+=min(.15,mismatch*.025);
    if(operation==8 || operation==9){
        // Favor pairs that move back to the same surface in both frames.
        cost+=min(.08,.01*length(f.xy+g.zw));
    }
    if(cost<best){best=cost;result=mix(a,b,timeFraction);}
}
bool bridge(vec2 pos,vec2 dir,vec4 newer,out vec4 value){
    if(dot(dir,dir)<100.0)return false;
    vec2 p=pos-dir*timeFraction,q=pos+dir*(1.0-timeFraction);
    if(!inside(p)||!inside(q))return false;
    if(length(vectors(p).xy-dir)>1.5 || length(vectors(q).zw+dir)>1.5)return false;
    vec4 a=bilinear(aImage,p),b=bilinear(bImage,q);
    if(distanceRGBA(a,b)<.04 && distanceRGBA(a,newer)>.05 &&
       distanceRGBA(a,bilinear(bImage,p))>.05 && distanceRGBA(b,bilinear(aImage,q))>.05){
        value=mix(a,b,timeFraction);
        return true;
    }
    return false;
}
// Native rigid-motion vectors map current to previous pixels. At an
// occluding edge prefer the visible surface. A rejected candidate falls
// through to image-space flow, or the current sample in low-cost mode.
bool surfaceWarp(vec2 pos,out vec4 result){
    vec4 v=texture(currentMotion,(pos+.5)/sourceSize);
    if(v.w<=0.){
        // The trailing edge may already be uncovered at the current
        // coordinate. Predict its current endpoint using the last velocity,
        // then refine using the actual vector at that endpoint.
        vec4 old=texture(previousMotion,(pos+.5)/sourceSize);
        if(old.w<=0.)return false;
        vec2 predicted=pos+old.xy*sourceSize*(1.-timeFraction);
        if(!inside(predicted))return false;
        v=texture(currentMotion,(predicted+.5)/sourceSize);
        if(v.w<=0.)return false;
    }
    vec2 shift=v.xy*sourceSize;
    vec2 p=pos-shift*timeFraction, q=p+shift;
    if(!inside(p) || !inside(q))return false;
    vec4 prev=texture(previousMotion,(p+.5)/sourceSize);
    vec4 next=texture(currentMotion,(q+.5)/sourceSize);
    if(next.w<=0. || prev.z<=0. || abs(prev.z-next.z)>.065 ||
       length((next.xy-v.xy)*sourceSize)>2.0){
        // At a leading silhouette the destination pixel still belongs
        // to the old background until the object actually covers it.
        float prior=texture(previousMotion,(pos+.5)/sourceSize).z;
        result=(prior<=0. || prior>v.z+.065) && next.w>0. ?
               bilinear(aImage,pos):bilinear(bImage,pos);
        return true;
    }
    result=mix(bilinear(aImage,p),bilinear(bImage,q),timeFraction);
    return true;
}
vec4 between(vec2 pos){
    vec4 newer=bilinear(bImage,pos);
    float delta=distanceRGBA(bilinear(aImage,pos),newer);
    if(delta<.012 && operation==9){
        ivec2 tile=clamp(ivec2(floor((pos+.5)/6.0)),ivec2(0),textureSize(historyImage,0)-1);
        vec4 paths=(floor(texelFetch(historyImage,tile,0)*255.0+.5)-128.0)*.5;
        vec4 sampleColor;
        if(bridge(pos,paths.xy,newer,sampleColor))return sampleColor;
        if(bridge(pos,paths.zw,newer,sampleColor))return sampleColor;
        return newer;
    }
    if(delta<.012 && operation!=8)return newer;
    vec4 result=newer;
    float best=min(delta,.25);
    vec4 v=vectors(pos);
    if(operation==8 && delta<.012){
        // A fast object can cross a previously empty gap. Reject a putative
        // bridge unless *both* endpoints agree and both contain motion.
        for(int i=0;i<8;i++){
            float d=i<4?12.0:24.0;
            vec2 off=(i%4)<2?vec2(d,0):vec2(0,d);
            vec4 n=vectors(pos+((i%2)==0?off:-off));
            vec2 dir=dot(n.xy,n.xy)>dot(n.zw,n.zw)?n.xy:-n.zw;
            vec4 sampleColor;
            if(bridge(pos,dir,newer,sampleColor))return sampleColor;
        }
        return newer;
    }
    candidate(pos,v.xy,best,result);
    candidate(pos,-v.zw,best,result);
    // Sparse neighboring candidates cover block boundaries and disocclusions.
    if(best>.02){
        for(int i=0;i<4;i++){
            vec2 offset=i<2?vec2(6,0):vec2(0,6);
            vec4 n=vectors(pos+((i%2)==0?offset:-offset));
            candidate(pos,n.xy,best,result);
            candidate(pos,-n.zw,best,result);
            if(best<.01)break;
        }
    }
    return mix(result,newer,smoothstep(.07,.25,best));
}
// aImage is the current low-res frame. Reproject the previous high-res
// result, checking it against the previous *real* samples in bImage.
vec4 reconstruct(vec2 pos){
    vec4 now=spatial(pos);
    vec2 back=vectors(pos).zw;
    vec2 old=pos+back;
    if(!inside(old))return now;
    float disagreement=length(back+vectors(old).xy);
    float error=distanceRGBA(bilinear(aImage,pos),bilinear(bImage,old));
    float weight=historyWeight*(1.0-smoothstep(.025,.18,error))*
                 (1.0-smoothstep(.5,3.0,disagreement));
    if(weight<=0.0)return now;
    vec4 past=opaqueSource!=0?vec4(textureLod(historyImage,(old+.5)/sourceSize,0.0).rgb,1.0)
                              :bilinear(bImage,old);
    vec2 i=floor(pos);
    vec4 a=samplePixel(aImage,i),b=samplePixel(aImage,i+vec2(1,0));
    vec4 c=samplePixel(aImage,i+vec2(0,1)),d=samplePixel(aImage,i+vec2(1,1));
    vec4 lo=min(min(a,b),min(c,d)),hi=max(max(a,b),max(c,d));
    return mix(now,clamp(past,lo,hi),weight);
}
void main(){
    vec2 pos=uv*sourceSize-.5;
    vec4 outColor;
    bool temporal=operation==2 || operation==4 || operation==6 || operation==8 || operation==9;
    if(temporal && (timeFraction==0.0 || timeFraction==1.0)){
        outColor=timeFraction==0.0?bilinear(aImage,pos):bilinear(bImage,pos);
    }else if(operation==10 || operation==11){
        if(!surfaceWarp(pos,outColor))
            outColor=operation==10?between(pos):bilinear(bImage,pos);
    }else if(operation==6 || operation==8 || operation==9)outColor=between(pos);
    else if(operation==7)outColor=reconstruct(pos);
    else if(temporal){
        vec2 p=pos-motion*timeFraction;
        vec2 q=pos+motion*(1.0-timeFraction);
        vec4 a=bilinear(aImage,p),b=bilinear(bImage,q);
        // Where one warped sample is out of frame use the available one.
        // This is not an occlusion detector; independently moving objects need
        // separate layers or application-specific motion fields.
        if(operation==4){
            // Reject a disocclusion instead of blending unrelated surfaces.
            bool stationary=all(equal(motion,vec2(0.0)));
            vec4 newer=stationary?b:bilinear(bImage,pos);
            if(!inside(p)||!inside(q))outColor=newer;
            else{
                vec4 delta=abs(a-b);
                float difference=max(max(delta.r,delta.g),max(delta.b,delta.a));
                float confidence=1.0-smoothstep(.07,.30,difference);
                if(!stationary && difference>.02 && contrast(bilinear(aImage,pos),newer)<.005)confidence=0.0;
                outColor=mix(newer,mix(a,b,timeFraction),confidence);
            }
        }else if(!inside(p)&&inside(q))outColor=b;
        else if(!inside(q)&&inside(p))outColor=a;
        else outColor=mix(a,b,timeFraction);
    }else if(operation==1 || operation==3)outColor=spatial(pos);
    else if(operation==5)outColor=samplePixel(aImage,floor(pos+.5));
    else outColor=bilinear(aImage,pos);
    color=vec4(outColor.a>0.000001?clamp(outColor.rgb/outColor.a,0.0,1.0):vec3(0),outColor.a);
}
)GLSL";

#include "MotionFlow.h"
constexpr int Flow=6,Temporal=7,Pyramid=8,Cascade=9;
bool hierarchical(int op){return op==Pyramid || op==Cascade;}
bool usesFlow(int op){return op==Flow || hierarchical(op);}
void shutdown(){
    if(trajectoryProgram&&g_glAlive)gl.DeleteProgram(trajectoryProgram);
    trajectoryProgram=0;
    if(flowProgram&&g_glAlive)gl.DeleteProgram(flowProgram);
    flowProgram=0;
    if(program&&g_glAlive)gl.DeleteProgram(program);
    if(linearSampler&&g_glAlive)gl.DeleteSamplers(1,&linearSampler);
    linearSampler=0;
    program=0;presentationFilter=0;presentationSharpness=.25f;
}
struct Uniforms {
    GLint a,b,size,operation,sharpness,time,opaque,motion,field,history,weight,vectorScale;
} locations{};
void prepare(){
    if(program && linearSampler)return;
    if(!program)program=Pipeline::makeProgram(vertex,fragment);
    gl.GenSamplers(1,&linearSampler);
    if(!linearSampler)throw std::runtime_error("TRE could not allocate interpolation sampler");
    gl.SamplerParameteri(linearSampler,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
    gl.SamplerParameteri(linearSampler,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    gl.SamplerParameteri(linearSampler,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
    gl.SamplerParameteri(linearSampler,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    auto u=[](const char* name){return gl.GetUniformLocation(program,name);};
    locations={u("aImage"),u("bImage"),u("sourceSize"),u("operation"),u("sharpness"),
               u("timeFraction"),u("opaqueSource"),u("motion"),u("flowMap"),u("historyImage"),u("historyWeight"),u("vectorScale")};
}
float unit(float value,const char* name){
    if(!(value>=0&&value<=1))throw py::value_error((std::string("TRE ")+name+" must be finite in [0,1].").c_str());
    return value;
}
int filter(const std::string& mode){
    if(mode=="bilinear")return 0;
    if(mode=="adaptive")return 1;
    if(mode=="fast")return 3;
    if(mode=="nearest")return 5;
    if(mode=="temporal")return Temporal;
    throw py::value_error("TRE upscale mode must be bilinear, adaptive, fast, nearest or temporal.");
}
int interpolation(const std::string& mode){
    if(mode=="blend")return 2;
    if(mode=="guarded")return 4;
    if(mode=="flow")return Flow;
    if(mode=="pyramid")return Pyramid;
    if(mode=="cascade")return Cascade;
    throw py::value_error("TRE interpolation mode must be blend, guarded, flow, pyramid or cascade.");
}

// State is local to this GPU pass. Framebuffer resize and the shader must not
// disrupt an already queued HUD, camera pass, texture upload or the next frame.
struct State {
    GLint read=0,draw=0,viewport[4]{},active=0,texture[6]{},sampler[6]{},shader=0,vao=0;
    GLboolean depth,blend,scissor,cull,dither,write[4]{};
    int units;
    explicit State(bool temporal=false,bool extra=false):units(extra?6:temporal?4:2){
        glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING,&read);
        glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING,&draw);
        glGetIntegerv(GL_VIEWPORT,viewport);
        glGetIntegerv(GL_CURRENT_PROGRAM,&shader);
        glGetIntegerv(GL_VERTEX_ARRAY_BINDING,&vao);
        glGetIntegerv(GL_ACTIVE_TEXTURE,&active);
        for(int i=0;i<units;++i){
            gl.ActiveTexture(GL_TEXTURE0+i);
            glGetIntegerv(GL_TEXTURE_BINDING_2D,&texture[i]);
            glGetIntegerv(GL_SAMPLER_BINDING,&sampler[i]);
        }
        gl.ActiveTexture(GL_TEXTURE0);
        dither=glIsEnabled(GL_DITHER);depth=glIsEnabled(GL_DEPTH_TEST);blend=glIsEnabled(GL_BLEND);
        scissor=glIsEnabled(GL_SCISSOR_TEST);cull=glIsEnabled(GL_CULL_FACE);
        glGetBooleanv(GL_COLOR_WRITEMASK,write);
    }
    ~State(){
        gl.BindFramebuffer(GL_READ_FRAMEBUFFER,GLuint(read));
        gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER,GLuint(draw));
        glViewport(viewport[0],viewport[1],viewport[2],viewport[3]);
        gl.UseProgram(GLuint(shader));gl.BindVertexArray(GLuint(vao));
        for(int i=0;i<units;++i){
            gl.ActiveTexture(GL_TEXTURE0+i);glBindTexture(GL_TEXTURE_2D,GLuint(texture[i]));
            gl.BindSampler(i,GLuint(sampler[i]));
        }
        gl.ActiveTexture(GLenum(active));
        auto toggle=[](GLenum state,GLboolean on){if(on)glEnable(state);else glDisable(state);};
        toggle(GL_DITHER,dither);toggle(GL_DEPTH_TEST,depth);toggle(GL_BLEND,blend);toggle(GL_SCISSOR_TEST,scissor);toggle(GL_CULL_FACE,cull);
        glColorMask(write[0],write[1],write[2],write[3]);
        glPolygonMode(GL_FRONT_AND_BACK,g_wireframe?GL_LINE:GL_FILL);
    }
};
void beginPass(GLuint shader,GLuint a,GLuint b,bool opaque){
    glDisable(GL_DEPTH_TEST);glDisable(GL_BLEND);glDisable(GL_SCISSOR_TEST);glDisable(GL_CULL_FACE);
    glColorMask(GL_TRUE,GL_TRUE,GL_TRUE,GL_TRUE);
    glPolygonMode(GL_FRONT_AND_BACK,GL_FILL);
    gl.UseProgram(shader);gl.BindVertexArray(g_hudQuad.vao);
    for(int i=0;i<2;++i){
        gl.ActiveTexture(GL_TEXTURE0+i);gl.BindSampler(i,opaque?linearSampler:0);glBindTexture(GL_TEXTURE_2D,i?b:a);
    }
}
std::shared_ptr<Canvas> estimate(GLuint a,GLuint b,int w,int h,std::array<float,2> seed,bool opaque,bool pyramid=false){
    prepare();prepareFlow();
    std::shared_ptr<Canvas> parent;
    for(int level=pyramid?4:0;;level/=2){
        int stride=6*std::max(level,1);
        auto map=outputPool::acquire((w+stride-1)/stride,(h+stride-1)/stride);
        beginPass(flowProgram,a,b,opaque);
        glDisable(GL_DITHER);
        gl.Uniform1i(flowLocations.a,0);
        gl.Uniform1i(flowLocations.b,1);
        gl.Uniform1i(flowLocations.opaque,opaque?1:0);
        gl.Uniform2f(flowLocations.motion,seed[0],seed[1]);
        gl.Uniform1i(flowLocations.level,level);
        gl.Uniform1i(flowLocations.radius,4);
        gl.Uniform1i(flowLocations.taps,13);
        gl.Uniform1i(flowLocations.parent,parent?2:0);
        if(parent){
            gl.ActiveTexture(GL_TEXTURE0+2);
            gl.BindSampler(2,linearSampler);
            glBindTexture(GL_TEXTURE_2D,parent->image->id);
        }
        glDrawArrays(GL_TRIANGLES,0,3);
        ++stats.motionPasses;
        if(level<=1)return map;
        parent=std::move(map);
    }
}
std::shared_ptr<Canvas> trajectories(const Canvas& field){
    prepareTrajectories();
    auto paths=outputPool::acquire(field.width,field.height);
    beginPass(trajectoryProgram,field.image->id,field.image->id,true);
    glDisable(GL_DITHER);
    gl.Uniform1i(trajectoryField,0);
    glDrawArrays(GL_TRIANGLES,0,3);
    ++stats.motionPasses;
    return paths;
}
void draw(GLuint a,GLuint b,int w,int h,int operation,float sharpness,float t=0,
          std::array<float,2> motion={0,0},bool opaque=false,GLuint field=0,GLuint history=0,float weight=0,bool pyramid=false,GLuint prev=0,GLuint curr=0){
    prepare();
    beginPass(program,a,b,opaque);
    if(prev && curr){
        gl.ActiveTexture(GL_TEXTURE0+4);gl.BindSampler(4,0);glBindTexture(GL_TEXTURE_2D,prev);
        gl.ActiveTexture(GL_TEXTURE0+5);gl.BindSampler(5,0);glBindTexture(GL_TEXTURE_2D,curr);
        gl.Uniform1i(gl.GetUniformLocation(program,"previousMotion"),4);
        gl.Uniform1i(gl.GetUniformLocation(program,"currentMotion"),5);
    }
    if(field){
        gl.ActiveTexture(GL_TEXTURE0+2);gl.BindSampler(2,linearSampler);glBindTexture(GL_TEXTURE_2D,field);
        gl.ActiveTexture(GL_TEXTURE0+3);gl.BindSampler(3,linearSampler);glBindTexture(GL_TEXTURE_2D,history?history:b);
        gl.Uniform1i(locations.field,2);
        gl.Uniform1i(locations.history,3);
        gl.Uniform1f(locations.weight,weight);
        gl.Uniform1f(locations.vectorScale,pyramid || hierarchical(operation)?.5f:.25f);
        if(operation==Temporal)++stats.temporalFrames;
    }else{
        gl.Uniform1i(locations.field,0);
        gl.Uniform1i(locations.history,0);
    }
    gl.Uniform1i(locations.a,0);
    gl.Uniform1i(locations.b,1);
    gl.Uniform2f(locations.size,float(w),float(h));
    gl.Uniform1i(locations.operation,operation);
    gl.Uniform1f(locations.sharpness,sharpness);
    gl.Uniform1f(locations.time,t);
    gl.Uniform1i(locations.opaque,opaque?1:0);
    gl.Uniform2f(locations.motion,motion[0],motion[1]);
    glDrawArrays(GL_TRIANGLES,0,3);
}
void configure(const std::string& mode,float sharpness){
    checkTextureThread();requireWindowView("setUpscaling()");
    auto op=filter(mode);auto amount=unit(sharpness,"setUpscaling() sharpness");
    if(op){State state;prepare();if(op==Temporal)prepareFlow();}
    presentationFilter=op;presentationSharpness=amount;
}
void source(const std::shared_ptr<Canvas>& image){
    if(!image)throw py::value_error("TRE reconstruction requires a TextureSource.");
    image->check();
    if(!image->image || !image->image->id || image->width<1 || image->height<1)
        throw py::value_error("TRE reconstruction requires a complete GPU image.");
    if(image->rect!=std::array<float,4>{0,0,1,1})
        throw py::value_error("TRE reconstruction requires a full texture, not an atlas region.");
    if(std::string(image->image->format)!="rgba8")
        throw py::value_error("TRE reconstruction requires an RGBA8 source texture.");
}
std::shared_ptr<Canvas> generate(const std::shared_ptr<Canvas>& a,const std::shared_ptr<Canvas>& b,
                                 int w,int h,int op,float sharpness,float t,std::array<float,2> motion,float weight=0){
    checkTextureThread();requireWindowView("reconstruct texture");
    flushHud();
    const bool needFlow=op==Temporal || (usesFlow(op) && t>0 && t<1);
    State state(needFlow);
    MeasureStage timer{stats.upscaleMs};
    const GLuint x=a->image->id,y=b?b->image->id:x;
    std::shared_ptr<Canvas> map;
    if(needFlow)map=estimate(op==Temporal?y:x,op==Temporal?x:y,a->width,a->height,motion,false,hierarchical(op));
    auto paths=map && op==Cascade?trajectories(*map):nullptr;
    auto result=outputPool::acquire(w,h);
    draw(x,y,a->width,a->height,op,sharpness,t,motion,false,map?map->image->id:0,paths?paths->image->id:0,weight);
    if(glGetError()!=GL_NO_ERROR)throw std::runtime_error("TRE GPU reconstruction failed.");
    return result;
}
std::shared_ptr<Canvas> upscale(const std::shared_ptr<Canvas>& a,int w,int h,const std::string& mode,float sharpness,
                                const std::shared_ptr<Canvas>& previous,float history){
    checkTextureThread();source(a);
    if(w<a->width||h<a->height)throw py::value_error("TRE upscaleTexture() cannot downsample.");
    int op=filter(mode);unit(sharpness,"upscaleTexture() sharpness");
    unit(history,"upscaleTexture() history");
    if(previous){
        if(op!=Temporal)throw py::value_error("TRE previous requires temporal upscaling.");
        source(previous);
        if(previous->width!=a->width || previous->height!=a->height)
            throw py::value_error("TRE temporal upscaling needs matching source sizes.");
    }
    if(op==Temporal && (!previous || history==0))op=1;
    if(w==a->width&&h==a->height)op=0;
    return generate(a,previous,w,h,op,sharpness,0,{0,0},history);
}
std::shared_ptr<Canvas> interpolate(const std::shared_ptr<Canvas>& a,const std::shared_ptr<Canvas>& b,
                                    float t,std::array<float,2> motion,bool cut,const std::string& mode){
    const int op=interpolation(mode);
    checkTextureThread();source(b);unit(t,"interpolateFrames() t");
    if(cut)return generate(b,{},b->width,b->height,0,0,0,{0,0});
    source(a);
    if(!std::isfinite(motion[0])||!std::isfinite(motion[1])||
       std::abs(motion[0])>b->width||std::abs(motion[1])>b->height)
        throw py::value_error("TRE interpolateFrames motion must be finite and within the image size.");
    if(a->width!=b->width||a->height!=b->height)
        throw py::value_error("TRE interpolateFrames() needs matching source sizes or cut=True.");
    return generate(a,b,b->width,b->height,op,0,t,motion);
}
void bind(py::module_& m){
    m.def("upscaleTexture",&upscale,py::arg("source"),py::arg("width"),py::arg("height"),
          py::arg("mode")="adaptive",py::arg("sharpness")=.25f,py::kw_only(),
          py::arg("previous").none()=py::none(),py::arg("history")=.625f);
    m.def("interpolateFrames",&interpolate,py::arg("previous"),py::arg("current"),py::arg("t")=.5f,
          py::arg("motion")=std::array<float,2>{0,0},py::arg("cut")=false,py::arg("mode")="blend");
}
} // namespace reconstruction

bool presentAdaptive(const Presentation& rect){
    if(!reconstruction::presentationFilter || rect.w<w_x || rect.h<w_y || (rect.w==w_x && rect.h==w_y))return false;
    reconstruction::State state;
    gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER,0);
    glViewport(rect.x,rect.y,rect.w,rect.h);
    // A final scene already contains composited RGB; its incidental destination
    // alpha is not a transparency mask. Match normal presentation semantics.
    while(glGetError()!=GL_NO_ERROR){}
    reconstruction::draw(sceneTarget.color,sceneTarget.color,w_x,w_y,reconstruction::presentationFilter,reconstruction::presentationSharpness,0,{0,0},true);
    if(glGetError()!=GL_NO_ERROR)throw std::runtime_error("TRE adaptive presentation failed.");
    return true;
}
