#pragma once
// This pass runs on real desktop raster frames, before interpolation and UI.
// Store eye depth as log2(1+w), independent of the hardware depth encoding.
constexpr const char* stellaSource=R"GLSL(#version 330 core
in vec2 uv;
out vec4 color;
uniform sampler2D sceneImage, motionMap, oldImage, oldMotion;
uniform vec2 focal;
uniform float ao,ssr,hdr,history;
uniform int overlay;
float eye(vec2 p){
    return exp2(texture(motionMap,p).z)-1.;
}
vec3 position(vec2 p,float z){
    return vec3((p*2.-1.)*z/focal,-z);
}
bool onScreen(vec2 p){
    return all(greaterThanEqual(p,vec2(0))) && all(lessThan(p,vec2(1)));
}
vec3 tone(vec3 encoded){
    if(hdr<=0.)return encoded;
    vec3 x=pow(max(encoded,vec3(0)),vec3(2.2))*hdr;
    vec3 mapped=x*(2.51*x+.03)/(x*(2.43*x+.59)+.14);
    return pow(clamp(mapped,0.,1.),vec3(1./2.2));
}
void main(){
    vec4 source=texture(sceneImage,uv);
    if(overlay!=0){color=source;return;}
    vec2 pixel=1./vec2(textureSize(sceneImage,0));
    vec4 motion=texture(motionMap,uv);
    float z=exp2(motion.z)-1.;
    vec3 p=position(uv,z);
    vec3 derivative=cross(dFdx(p),dFdy(p));
    vec3 n=derivative*inversesqrt(max(1e-18,dot(derivative,derivative)));
    if(dot(n,p)>0.)n=-n;
    vec3 c=source.rgb;
    if(z>0. && ao>0.){
        // Two distances in each of six azimuths. Reject far geometry.
        float sum=0.;
        float radius=clamp(.22*focal.y/z,4.*pixel.y,.09);
        for(int i=0;i<6;i++){
            float angle=(float(i)+.25)*1.04719755;
            vec2 v=vec2(cos(angle)*focal.x/focal.y,sin(angle))*radius;
            float horizon=0.;
            for(int j=1;j<=2;j++){
                vec2 q=uv+v*(j==1?.28:1.);
                float depth=eye(q);
                if(depth<=0. || !onScreen(q))continue;
                vec3 delta=position(q,depth)-p;
                float len=max(.0001,length(delta));
                horizon=max(horizon,(dot(n,delta)/len-.055)*(1.-smoothstep(.1,1.,len)));
            }
            sum+=horizon;
        }
        c*=1.-ao*sum/6.;
    }
    float rough=clamp(abs(motion.w)-1.,0.,1.);
    if(z>0. && ssr>0. && rough<.85){
        vec3 ray=reflect(normalize(p),n);
        vec3 start=p+n*max(.01,z*.001);
        for(int i=1;i<=24;i++){
            float t=float(i)*(.025+.009*float(i))*max(1.,z*.2);
            vec3 q=start+t*ray;
            if(q.z>=-.001)break;
            vec2 coord=.5+.5*focal*q.xy/(-q.z);
            if(!onScreen(coord))break;
            float surface=eye(coord);
            float diff=-q.z-surface;
            if(surface>0. && diff>0. && diff<.04+t*.09){
                vec2 edge=min(coord,1.-coord);
                float k=smoothstep(0.,.08,min(edge.x,edge.y));
                c=mix(c,texture(sceneImage,coord).rgb,k*ssr*(1.-rough)*(1.-rough));
                break;
            }
        }
    }
    c=tone(c);
    vec2 back=uv-motion.xy;
    if(history>0. && motion.w>0. && onScreen(back)){
        float prev=texture(oldMotion,back).z;
        if(prev>0. && abs(prev-motion.z)<.045){
            vec3 lo=c,hi=c;
            for(int i=0;i<4;i++){
                vec2 stepUV=i<2?vec2(pixel.x,0):vec2(0,pixel.y);
                vec3 other=tone(texture(sceneImage,uv+(i%2==0?stepUV:-stepUV)).rgb);
                lo=min(lo,other);hi=max(hi,other);
            }
            vec3 previous=texture(oldImage,back).rgb;
            float blend=history*(1.-.6*smoothstep(.01,.09,length(motion.xy)));
            c=mix(c,clamp(previous,lo,hi),blend);
        }
    }
    color=vec4(c,source.a);
}
)GLSL";

struct StellaPass {
    RenderTarget ui,scratch;
    GLuint program=0;
    bool hasUI=false;
    void destroy(){
        ui.destroy();scratch.destroy();
        if(program)gl.DeleteProgram(program);
        *this={};
    }
    void prepare(){
        if(!program)program=Pipeline::makeProgram(reconstruction::vertex,stellaSource);
        reconstruction::prepare();
    }
    void finish(const RenderTarget& previous,bool valid){
        auto& s=stella::options;
        s.before.swap(s.now);s.now.clear();
        s.phase=(s.phase+1)%4;
        if(!s.ao && !s.reflection && !s.hdr && !s.taa)return;
        reconstruction::State save(true);
        prepare();
        scratch.resize(w_x,w_y,RenderTarget::BlurImage);
        scratch.bind();
        reconstruction::beginPass(program,sceneTarget.color,sceneTarget.motion,true);
        auto u=[&](const char* name){return gl.GetUniformLocation(program,name);};
        for(int i=1;i<=3;i++){
            gl.ActiveTexture(GL_TEXTURE0+i);
            gl.BindSampler(i,i==2?reconstruction::linearSampler:0);
            glBindTexture(GL_TEXTURE_2D,i==1?sceneTarget.motion:i==2?previous.color:previous.motion);
        }
        gl.Uniform1i(u("sceneImage"),0);gl.Uniform1i(u("motionMap"),1);
        gl.Uniform1i(u("oldImage"),2);gl.Uniform1i(u("oldMotion"),3);
        gl.Uniform1i(u("overlay"),0);
        gl.Uniform2f(u("focal"),float(g_proj.m[0]),float(g_proj.m[5]));
        gl.Uniform1f(u("ao"),s.ao);
        gl.Uniform1f(u("ssr"),s.reflection);
        gl.Uniform1f(u("hdr"),s.hdr?s.exposure:0.f);
        gl.Uniform1f(u("history"),valid && s.taa?.8f:0.f);
        glDrawArrays(GL_TRIANGLES,0,3);
        ++stats.cameraPasses;
        gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER,sceneTarget.fbo);
        gl.BlitFramebuffer(0,0,w_x,w_y,0,0,w_x,w_y,GL_COLOR_BUFFER_BIT,GL_NEAREST);
    }
    void composite(const Presentation& rect){
        if(!hasUI)return;
        reconstruction::State save(true);
        prepare();
        gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER,0);
        glViewport(rect.x,rect.y,rect.w,rect.h);
        reconstruction::beginPass(program,ui.color,ui.color,true);
        gl.Uniform1i(gl.GetUniformLocation(program,"overlay"),1);
        gl.Uniform1i(gl.GetUniformLocation(program,"sceneImage"),0);
        glEnable(GL_BLEND);
        glBlendFunc(GL_ONE,GL_ONE_MINUS_SRC_ALPHA);
        glDrawArrays(GL_TRIANGLES,0,3);
        glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
    }
};
