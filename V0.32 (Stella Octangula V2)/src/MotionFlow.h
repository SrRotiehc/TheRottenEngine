#pragma once
// One RGBA8 target shared by temporal reconstruction and interpolation.
// RG and BA hold independent forward/backward pixel offsets in 1/4 px units (1/2 px for pyramid).
// Use texelFetch: filtering across a motion boundary creates spurious vectors.
constexpr const char* motionFragment=R"GLSL(#version 330 core
uniform sampler2D aImage;
uniform sampler2D bImage;
uniform int opaqueSource;
uniform vec2 motion;
uniform sampler2D parentMap;
uniform int coarseRadius;
uniform int tapCount;
uniform int level; // 0 original flow, 4/2/1 hierarchical search
out vec4 field;

const ivec2 taps[13]=ivec2[13](
    ivec2(0,0),ivec2(3,0),ivec2(-3,0),ivec2(0,3),ivec2(0,-3),
    ivec2(3,3),ivec2(-3,-3),ivec2(-3,3),ivec2(3,-3),
    ivec2(5,0),ivec2(-5,0),ivec2(0,5),ivec2(0,-5));
const ivec2 directions[8]=ivec2[8](
    ivec2(1,0),ivec2(-1,0),ivec2(0,1),ivec2(0,-1),
    ivec2(1,1),ivec2(-1,1),ivec2(-1,-1),ivec2(1,-1));
vec4 reference[13];
ivec2 limit;
vec4 rawPixel(sampler2D s,ivec2 p){
    vec4 c=texelFetch(s,clamp(p,ivec2(0),limit),0);
    if(opaqueSource!=0)return vec4(c.rgb,1.0);
    return vec4(c.rgb*c.a,c.a);
}
// Sample a low-pass footprint directly from the original pair. This sparse
// pyramid never allocates two mip chains, nor touches asset sampler settings.
vec4 pixel(sampler2D s,ivec2 p){
    if(level<2)return rawPixel(s,p);
    p=p*level+level/2-1;
    if(opaqueSource!=0)
        return vec4(textureLod(s,vec2(p+1)/vec2(limit+1),0.0).rgb,1.0);
    return .25*(rawPixel(s,p)+rawPixel(s,p+ivec2(1,0))+
                rawPixel(s,p+ivec2(0,1))+rawPixel(s,p+ivec2(1,1)));
}
float cost(sampler2D dst,ivec2 p,ivec2 v){
    float err=0.0;
    for(int i=0;i<tapCount;i++){
        vec4 d=abs(reference[i]-pixel(dst,p+v+taps[i]));
        err+=max(max(d.r,d.g),max(d.b,d.a));
    }
    return err+dot(vec2(v),vec2(v))*(level==0?.00015:.000012);
}
vec2 matchBlock(sampler2D src,sampler2D dst,ivec2 p,ivec2 seed){
    for(int i=0;i<tapCount;i++)reference[i]=pixel(src,p+taps[i]);
    ivec2 best=ivec2(0);
    float score=cost(dst,p,best);
    if(score<.025)return vec2(0.0);
    if(any(notEqual(seed,best))){
        float c=cost(dst,p,seed);
        if(c<score){score=c;best=seed;}
    }
    if(level==4){
        // Cover the whole coarse range, even if the objects no longer overlap.
        for(int j=-coarseRadius;j<=coarseRadius;j++)for(int i=-coarseRadius;i<=coarseRadius;i++){
            ivec2 v=ivec2(i,j)*3;
            float c=cost(dst,p,v);
            if(c<score){best=v;score=c;}
        }
    }
    if(level>0 && score<.035)return vec2(best);
    for(int stepSize=level==0?8:2;stepSize>=1;stepSize/=2){
        ivec2 center=best;
        for(int i=0;i<8;i++){
            ivec2 v=center+directions[i]*stepSize;
            float c=cost(dst,p,v);
            if(c<score){best=v;score=c;}
        }
    }
    // Subpixel refinement at a local minimum of the photometric error.
    if(level>1 || score<.035)return vec2(best);
    vec2 left=vec2(cost(dst,p,best-ivec2(1,0)),cost(dst,p,best-ivec2(0,1)));
    vec2 right=vec2(cost(dst,p,best+ivec2(1,0)),cost(dst,p,best+ivec2(0,1)));
    vec2 offset=.5*(left-right)/max(left+right-2.0*score,vec2(.001));
    return vec2(best)+clamp(offset,-.5,.5);
}
void main(){
    limit=textureSize(aImage,0)-1;
    int stride=max(1,level);
    ivec2 block=ivec2(gl_FragCoord.xy);
    ivec2 p=min(block*6+3,limit/stride);
    ivec2 seed=ivec2(round(clamp(motion/float(stride),-15.0,15.0)));
    ivec2 back=-seed;
    if(level==1 || level==2){
        vec4 coarse=floor(texelFetch(parentMap,block/2,0)*255.0+.5)-128.0;
        seed=ivec2(round(coarse.xy*(.5/float(stride))));
        back=ivec2(round(coarse.zw*(.5/float(stride))));
    }
    vec2 forward=matchBlock(aImage,bImage,p,seed);
    vec2 backward=matchBlock(bImage,aImage,p,back);
    float scale=level==0?4.0:2.0*float(stride);
    field=clamp(round(vec4(forward,backward)*scale),-127.0,127.0)/255.0+128.0/255.0;
}
)GLSL";
inline GLuint flowProgram=0;
struct FlowUniforms { GLint a,b,opaque,motion,parent,level,radius,taps; };
inline FlowUniforms flowLocations{};

void prepareFlow(){
    if(flowProgram)return;
    flowProgram=Pipeline::makeProgram(vertex,motionFragment);
    auto u=[](const char* name){return gl.GetUniformLocation(flowProgram,name);};
    flowLocations={u("aImage"),u("bImage"),u("opaqueSource"),u("motion"),u("parentMap"),u("level"),u("coarseRadius"),u("tapCount")};
}

// Collect two distinct trajectories per six-pixel tile. A fast object can
// cross an unchanged background, even on a diagonal. Share these candidates
// across all pixels and fractions but validate endpoints at the actual time.
constexpr const char* trajectoryFragment=R"GLSL(#version 330 core
uniform sampler2D fieldMap;
out vec4 result;
const ivec2 axis[8]=ivec2[8](
    ivec2(1,0),ivec2(-1,0),ivec2(0,1),ivec2(0,-1),
    ivec2(1,1),ivec2(-1,-1),ivec2(1,-1),ivec2(-1,1));
ivec2 limit;
vec4 lookup(ivec2 cell){
    return (floor(texelFetch(fieldMap,clamp(cell,ivec2(0),limit),0)*255.0+.5)-128.0)*.5;
}
vec2 first,second;
float best,nextBest;
void consider(ivec2 cell,vec2 offset,vec2 velocity,bool reverse){
    if(dot(velocity,velocity)<100.0)return;
    // Reject motion pointing away from the tile. Score the segment's
    // closest approach, with a penalty for inconsistent round trips.
    float t=dot(-offset,velocity)/dot(velocity,velocity);
    if(t<.05 || t>.95)return;
    vec2 miss=offset+velocity*t;
    float score=dot(miss,miss);
    if(score>=nextBest)return;
    vec4 other=lookup(cell+ivec2(round(velocity/6.0)));
    vec2 error=velocity+(reverse?other.xy:other.zw);
    score+=min(64.0,4.0*dot(error,error));
    vec2 dir=reverse?-velocity:velocity;
    if(score<best){
        if(any(notEqual(dir,first))){nextBest=best;second=first;}
        first=dir;best=score;
    }else if(score<nextBest && any(notEqual(dir,first))){
        second=dir;nextBest=score;
    }
}
void main(){
    limit=textureSize(fieldMap,0)-1;
    ivec2 tile=ivec2(gl_FragCoord.xy);
    first=second=vec2(0.0);
    best=nextBest=180.0;
    for(int i=0;i<16;i++){
        ivec2 off=axis[i%8]*(i<8?2:4);
        ivec2 cell=tile+off;
        if(any(lessThan(cell,ivec2(0))) || any(greaterThan(cell,limit)))continue;
        vec4 v=lookup(cell);
        consider(cell,vec2(off)*6.0,v.xy,false);
        consider(cell,vec2(off)*6.0,v.zw,true);
    }
    result=(vec4(first,second)*2.0+128.0)/255.0;
}
)GLSL";
inline GLuint trajectoryProgram=0;
inline GLint trajectoryField=-1;
void prepareTrajectories(){
    if(trajectoryProgram)return;
    trajectoryProgram=Pipeline::makeProgram(vertex,trajectoryFragment);
    trajectoryField=gl.GetUniformLocation(trajectoryProgram,"fieldMap");
}
