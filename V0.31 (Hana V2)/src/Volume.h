#pragma once
// Immediate bounded volumetric integration on the current render view.
// A private depth snapshot prevents sampling an attached framebuffer texture.
namespace volume {
constexpr const char* vertex=R"GLSL(#version 330 core
out vec2 uv;
void main(){
    vec2 corner=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    uv=corner;
    gl_Position=vec4(corner*2.0-1.0,0.0,1.0);
}
)GLSL";
constexpr const char* fragment=R"GLSL(#version 330 core
in vec2 uv;
out vec4 FragColor;
uniform sampler2D sceneDepth;
uniform vec3 center,halfSize,rightAxis,upAxis,backAxis,tint,sun,noiseOffset;
uniform vec2 projectionScale;
uniform float nearPlane,farPlane,density,noiseAmount;
uniform int steps,logDepth;

float hash3(vec3 p){
    // Hash integer lattice coordinates without platform-sensitive sine.
    p=fract(p*vec3(.1031,.1030,.0973));
    p+=dot(p,p.yxz+33.33);
    return fract((p.x+p.y)*p.z);
}
float valueNoise(vec3 p){
    vec3 i=floor(p), f=fract(p);
    f=f*f*(3.0-2.0*f);
    return mix(mix(mix(hash3(i),hash3(i+vec3(1,0,0)),f.x),
                   mix(hash3(i+vec3(0,1,0)),hash3(i+vec3(1,1,0)),f.x),f.y),
               mix(mix(hash3(i+vec3(0,0,1)),hash3(i+vec3(1,0,1)),f.x),
                   mix(hash3(i+vec3(0,1,1)),hash3(i+vec3(1,1,1)),f.x),f.y),f.z);
}
float cloud(vec3 p){
    // Smooth finite ellipsoid in a box; noise changes actual density, not
    // merely the color of a surface or billboard.
    float envelope=1.0-smoothstep(.38,1.0,length(p));
    if(envelope<=0.0 || noiseAmount==0.0)return envelope;
    vec3 q=p*3.0+noiseOffset;
    float n=.57*valueNoise(q)+.28*valueNoise(q*2.03)+.15*valueNoise(q*4.11);
    return envelope*mix(1.0,smoothstep(.23,.72,n),noiseAmount);
}
bool slab(float origin,float direction,inout float lo,inout float hi){
    if(abs(direction)<1e-12)return abs(origin)<=1.0;
    float a=(-1.0-origin)/direction, b=(1.0-origin)/direction;
    lo=max(lo,min(a,b));hi=min(hi,max(a,b));
    return hi>lo;
}
void main(){
    vec3 eye=normalize(vec3((uv*2.0-1.0)/projectionScale,-1.0));
    vec3 ray=rightAxis*eye.x+upAxis*eye.y+backAxis*eye.z;
    // Eye-space depth is linearized with the same near/far/log convention
    // as the regular camera shaders, then converted to distance on this ray.
    float d=texture(sceneDepth,uv).r;
    float z=logDepth!=0?nearPlane*exp2(d*log2(farPlane/nearPlane)):
        nearPlane/((1.0-d)+d*(nearPlane/farPlane));
    float lo=nearPlane/-eye.z, hi=min(z,farPlane)/-eye.z;
    vec3 origin=-center/halfSize, direction=ray/halfSize;
    if(!slab(origin.x,direction.x,lo,hi) ||
       !slab(origin.y,direction.y,lo,hi) ||
       !slab(origin.z,direction.z,lo,hi))discard;
    float segment=(hi-lo)/float(steps);
    // Front-to-back Beer-Lambert integration of participating medium.
    // Gradient toward the configured directional sun approximates local
    // self-shading without another unbounded ray march.
    float transmittance=1.0;
    vec3 radiance=vec3(0);
    vec3 localSun=normalize(sun/halfSize)*.12;
    vec3 p=origin+direction*(lo+segment*.5);
    for(int i=0;i<128;++i){
        if(i>=steps || transmittance<.002)break;
        float field=cloud(p);
        if(field>0.0){
            float alpha=1.0-exp(-field*density*segment);
            float light=clamp(.72+1.3*(field-cloud(p+localSun)),.38,1.0);
            radiance+=transmittance*alpha*tint*light;
            transmittance*=1.0-alpha;
        }
        p+=direction*segment;
    }
    float alpha=1.0-transmittance;
    if(alpha<.0001)discard;
    FragColor=vec4(radiance/alpha,alpha);
}
)GLSL";

struct Program {
    GLuint id=0;
    GLint center,halfSize,rightAxis,upAxis,backAxis,tint,sun,noiseOffset,
          projectionScale,nearPlane,farPlane,density,noiseAmount,steps,logDepth,sceneDepth;
    void build(){
        if(id)return;
        id=Pipeline::makeProgram(vertex,fragment);
        auto loc=[&](const char* n){return gl.GetUniformLocation(id,n);};
#define TRE_VOLUME_UNIFORM(name) name=loc(#name)
        TRE_VOLUME_UNIFORM(center);TRE_VOLUME_UNIFORM(halfSize);
        TRE_VOLUME_UNIFORM(rightAxis);TRE_VOLUME_UNIFORM(upAxis);TRE_VOLUME_UNIFORM(backAxis);
        TRE_VOLUME_UNIFORM(tint);TRE_VOLUME_UNIFORM(sun);TRE_VOLUME_UNIFORM(noiseOffset);
        TRE_VOLUME_UNIFORM(projectionScale);TRE_VOLUME_UNIFORM(nearPlane);TRE_VOLUME_UNIFORM(farPlane);
        TRE_VOLUME_UNIFORM(density);TRE_VOLUME_UNIFORM(noiseAmount);TRE_VOLUME_UNIFORM(steps);
        TRE_VOLUME_UNIFORM(logDepth);TRE_VOLUME_UNIFORM(sceneDepth);
#undef TRE_VOLUME_UNIFORM
    }
    void destroy(){if(id && g_glAlive)gl.DeleteProgram(id);id=0;}
};
Program program;
RenderTarget depthCopy;
void shutdown(){depthCopy.destroy();program.destroy();}

void draw(const phys::Vec& pos,const phys::Vec& size,const Color& color,
          float density,float noise,int steps,const phys::Vec& offset){
#ifdef TRE_WEB_EXPERIMENT
    throw std::runtime_error("TRE WebGL experimental volumetric rendering is not implemented.");
#endif

    checkTextureThread();
#ifdef TRE_EXPERIMENTAL_GLES30
    throw py::value_error("TRE volumes require the experimental GLES 3.2 backend.");
#endif
    if(offscreenAlphaCapture)
        throw py::value_error("TRE transparent capture supports HUD drawing only.");
    auto valid=[](double x,double low,double high){return std::isfinite(x)&&x>=low&&x<=high;};
    for(int k=0;k<3;++k){
        if(!std::isfinite(pos[k]) || !valid(size[k],.001,1.e6) || !valid(offset[k],-1000,1000))
            throw py::value_error("TRE renderVolume() needs finite position, sizes in [.001,1000000] and offsets in [-1000,1000].");
    }
    auto rgb=checkColor(color);
    if(!valid(density,0,100)||!valid(noise,0,1)||steps<8||steps>128)
        throw py::value_error("TRE renderVolume() expects density in [0,100], noise in [0,1] and steps in [8,128].");
    if(density==0)return;
    g_camera.follow();
    if(g_camera.dirty)applyProjection();
    phys::Vec relative{};
    double radius=0.,distance=0.;
    for(int k=0;k<3;++k){
        relative[k]=pos[k]-g_camera.pos[k]-(k<2?cameraShake[k]:0.);
        if(!std::isfinite(relative[k]))throw py::value_error("TRE volume camera-relative position overflow.");
        radius=std::hypot(radius,size[k]*.5);
        distance=std::hypot(distance,relative[k]);
    }
    // A volume entirely beyond the far sphere enclosing the frustum
    // cannot contribute. Use a generous bound including diagonal rays.
    const double maxRay=std::hypot(1.,std::hypot(1./g_proj.m[0],1./g_proj.m[5]));
    if(distance-radius>g_camera.renderDepth*maxRay)return;
    if(distance>1.e7 || g_camera.renderDepth>1.e7)
        throw py::value_error("TRE renderVolume() supports camera-relative volumes and render depth up to 10000000 units.");
    // Allocate/compile before changing the frame. No cost in ordinary games.
    program.build();
    depthCopy.resize(w_x,w_y,RenderTarget::ShadowDepth);
    // Drain in the normal submission order. Opaque depth must already exist.
    flushHud();
    beginFrame();
    flushScene();
    bindScene();
    gl.ActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D,depthCopy.depth);
    gl.BindSampler(0,0);
    // Copy depth from either a window drawable or the active TRE scene FBO.
    // This does not require matching the default framebuffer's depth format.
    while(glGetError()!=GL_NO_ERROR){}
    glCopyTexSubImage2D(GL_TEXTURE_2D,0,0,0,0,0,w_x,w_y);
    if(glGetError()!=GL_NO_ERROR){
        glBindTexture(GL_TEXTURE_2D,0);
        throw std::runtime_error("TRE renderVolume() could not copy the current scene depth.");
    }
    auto basis=Camera::basis({g_camera.yaw,g_camera.pitch,g_camera.roll});
    auto vec=[&](GLint loc,const auto& v,double scale=1.){
        gl.Uniform3f(loc,float(v[0]*scale),float(v[1]*scale),float(v[2]*scale));
    };
    gl.UseProgram(program.id);
    gl.Uniform1i(program.sceneDepth,0);
    vec(program.center,relative);vec(program.halfSize,size,.5);
    vec(program.rightAxis,basis[0]);vec(program.upAxis,basis[1]);vec(program.backAxis,basis[2]);
    vec(program.tint,rgb,1./255.);vec(program.sun,lighting.direction);vec(program.noiseOffset,offset);
    gl.Uniform2f(program.projectionScale,float(g_proj.m[0]),float(g_proj.m[5]));
    gl.Uniform1f(program.nearPlane,float(Camera::nearPlane));
    gl.Uniform1f(program.farPlane,float(g_camera.renderDepth));
    gl.Uniform1i(program.logDepth,g_camera.renderDepth>Camera::defaultRenderDepth);
    gl.Uniform1f(program.density,density);gl.Uniform1f(program.noiseAmount,noise);
    gl.Uniform1i(program.steps,steps);
    glDisable(GL_DEPTH_TEST);
    glDepthMask(GL_FALSE);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
    glPolygonMode(GL_FRONT_AND_BACK,GL_FILL);
    gl.BindVertexArray(g_hudQuad.vao);
    glDrawArrays(GL_TRIANGLES,0,3);
    gl.BindVertexArray(0);
    glBindTexture(GL_TEXTURE_2D,0);
    glDisable(GL_BLEND);
    glDepthMask(GL_TRUE);
    glEnable(GL_DEPTH_TEST);
    glPolygonMode(GL_FRONT_AND_BACK,g_wireframe?GL_LINE:GL_FILL);
    ++stats.draws3D;
    ++stats.triangles;
}
} // volume
