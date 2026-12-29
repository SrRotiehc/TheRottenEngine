#pragma once
// Optional spatial reconstruction and bounded, application-driven frame interpolation.
// No implicit temporal history, third-party SDK or extra simulation/presentation.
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
void main(){
    vec2 pos=uv*sourceSize-.5;
    vec4 outColor;
    bool temporal=operation==2 || operation==4;
    if(temporal && (timeFraction==0.0 || timeFraction==1.0)){
        outColor=timeFraction==0.0?bilinear(aImage,pos):bilinear(bImage,pos);
    }else if(temporal){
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

void shutdown(){
    if(program&&g_glAlive)gl.DeleteProgram(program);
    if(linearSampler&&g_glAlive)gl.DeleteSamplers(1,&linearSampler);
    linearSampler=0;
    program=0;presentationFilter=0;presentationSharpness=.25f;
}
struct Uniforms {
    GLint a,b,size,operation,sharpness,time,opaque,motion;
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
               u("timeFraction"),u("opaqueSource"),u("motion")};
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
    throw py::value_error("TRE upscale mode must be bilinear, adaptive, fast or nearest.");
}
int interpolation(const std::string& mode){
    if(mode=="blend")return 2;
    if(mode=="guarded")return 4;
    throw py::value_error("TRE interpolation mode must be blend or guarded.");
}

// State is local to this GPU pass. Framebuffer resize and the shader must not
// disrupt an already queued HUD, camera pass, texture upload or the next frame.
struct State {
    GLint read=0,draw=0,viewport[4]{},active=0,texture[2]{},sampler[2]{},shader=0,vao=0;
    GLboolean depth,blend,scissor,cull,write[4]{};
    State(){
        glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING,&read);
        glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING,&draw);
        glGetIntegerv(GL_VIEWPORT,viewport);
        glGetIntegerv(GL_CURRENT_PROGRAM,&shader);
        glGetIntegerv(GL_VERTEX_ARRAY_BINDING,&vao);
        glGetIntegerv(GL_ACTIVE_TEXTURE,&active);
        for(int i=0;i<2;++i){
            gl.ActiveTexture(GL_TEXTURE0+i);
            glGetIntegerv(GL_TEXTURE_BINDING_2D,&texture[i]);
            glGetIntegerv(GL_SAMPLER_BINDING,&sampler[i]);
        }
        gl.ActiveTexture(GL_TEXTURE0);
        depth=glIsEnabled(GL_DEPTH_TEST);blend=glIsEnabled(GL_BLEND);
        scissor=glIsEnabled(GL_SCISSOR_TEST);cull=glIsEnabled(GL_CULL_FACE);
        glGetBooleanv(GL_COLOR_WRITEMASK,write);
    }
    ~State(){
        gl.BindFramebuffer(GL_READ_FRAMEBUFFER,GLuint(read));
        gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER,GLuint(draw));
        glViewport(viewport[0],viewport[1],viewport[2],viewport[3]);
        gl.UseProgram(GLuint(shader));gl.BindVertexArray(GLuint(vao));
        for(int i=0;i<2;++i){
            gl.ActiveTexture(GL_TEXTURE0+i);glBindTexture(GL_TEXTURE_2D,GLuint(texture[i]));
            gl.BindSampler(i,GLuint(sampler[i]));
        }
        gl.ActiveTexture(GLenum(active));
        auto toggle=[](GLenum state,GLboolean on){if(on)glEnable(state);else glDisable(state);};
        toggle(GL_DEPTH_TEST,depth);toggle(GL_BLEND,blend);toggle(GL_SCISSOR_TEST,scissor);toggle(GL_CULL_FACE,cull);
        glColorMask(write[0],write[1],write[2],write[3]);
        glPolygonMode(GL_FRONT_AND_BACK,g_wireframe?GL_LINE:GL_FILL);
    }
};
void draw(GLuint a,GLuint b,int w,int h,int operation,float sharpness,float t=0,
          std::array<float,2> motion={0,0},bool opaque=false){
    prepare();
    glDisable(GL_DEPTH_TEST);glDisable(GL_BLEND);glDisable(GL_SCISSOR_TEST);glDisable(GL_CULL_FACE);
    glColorMask(GL_TRUE,GL_TRUE,GL_TRUE,GL_TRUE);
    glPolygonMode(GL_FRONT_AND_BACK,GL_FILL);
    gl.UseProgram(program);gl.BindVertexArray(g_hudQuad.vao);
    for(int i=0;i<2;++i){
        gl.ActiveTexture(GL_TEXTURE0+i);gl.BindSampler(i,opaque?linearSampler:0);glBindTexture(GL_TEXTURE_2D,i?b:a);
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
    if(op){State state;prepare();}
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
                                 int w,int h,int op,float sharpness,float t,std::array<float,2> motion){
    checkTextureThread();requireWindowView("reconstruct texture");
    flushHud();
    State state;
    MeasureStage timer{stats.upscaleMs};
    auto result=outputPool::acquire(w,h);
    draw(a->image->id,b?b->image->id:a->image->id,a->width,a->height,op,sharpness,t,motion);
    if(glGetError()!=GL_NO_ERROR)throw std::runtime_error("TRE GPU reconstruction failed.");
    return result;
}
std::shared_ptr<Canvas> upscale(const std::shared_ptr<Canvas>& a,int w,int h,const std::string& mode,float sharpness){
    checkTextureThread();source(a);
    if(w<a->width||h<a->height)throw py::value_error("TRE upscaleTexture() cannot downsample.");
    int op=filter(mode);unit(sharpness,"upscaleTexture() sharpness");
    if(w==a->width&&h==a->height)op=0;
    return generate(a,{},w,h,op,sharpness,0,{0,0});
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
    m.def("setUpscaling",&configure,py::arg("mode")="bilinear",py::arg("sharpness")=.25f);
    m.def("upscaleTexture",&upscale,py::arg("source"),py::arg("width"),py::arg("height"),
          py::arg("mode")="adaptive",py::arg("sharpness")=.25f);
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
