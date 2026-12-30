#pragma once
// The light pass and the camera pass use the same vertex layout, UV convention
// and alpha tests. Coordinates stay relative to the camera for large worlds.
const char* VERTEX_SHADER_SRC=R"GLSL(#version 330 core
layout(location=0) in vec3 aPos;
layout(location=1) in vec2 aUV;
layout(location=2) in vec3 aNormal;
layout(location=3) in vec4 aJoints;
layout(location=4) in vec4 aWeights;
layout(location=5) in mat4 iClip;
layout(location=9) in mat3x4 iModelRows;
layout(location=12) in mat3 iNormal;
layout(location=15) in vec4 iShade;
uniform mat4 uMVP, uModel, uNormal, uLightView;
#ifndef GL_ES
uniform mat4 uPrevious;
uniform vec2 uJitter;
uniform int uTemporal;
out vec4 oldClip,newClip;
#endif
uniform bool uInstanced, uSkinned, uStatic;
uniform vec2 uUVBase,uUVScale;
#if !defined(TRE_WEB_CPU_SKIN) && !defined(TRE_CPU_SKINNING_ONLY)
uniform samplerBuffer uPalette;
#endif
uniform vec3 uShade;
out vec2 vUV;
out vec3 vP, vN, vLight;
flat out vec3 vShade;
flat out float vOpacity;
#ifdef EXTENDED_DEPTH
uniform vec3 uDepthRange;
#endif

#if !defined(TRE_WEB_CPU_SKIN) && !defined(TRE_CPU_SKINNING_ONLY)
vec3 transformRows(int row,vec4 v) {
    return vec3(dot(texelFetch(uPalette,row),v),
                dot(texelFetch(uPalette,row+1),v),
                dot(texelFetch(uPalette,row+2),v));
}
#endif
void main(){
    vec4 p=vec4(aPos,1);
    vec3 n=aNormal;
#if !defined(TRE_WEB_CPU_SKIN) && !defined(TRE_CPU_SKINNING_ONLY)
    if (uSkinned) {
        vec3 position=vec3(0);
        n=vec3(0);
        for (int j=0;j<4;++j) {
            float weight=aWeights[j];
            if (weight==0.0) break;
            int row=6*int(aJoints[j]);
            position+=weight*transformRows(row,p);
            n+=weight*transformRows(row+3,vec4(aNormal,0));
        }
        p.xyz=position;
        float len=length(n);
        if (len>1e-12) n/=len;
    }
#endif
    vOpacity=uInstanced && !uStatic?iShade.a:1.0;
    if (uInstanced) {
        gl_Position=iClip*p;
        if(uStatic)gl_Position=uMVP*gl_Position;
        vP=transpose(iModelRows)*p;
        if(uStatic)vP+=uModel[3].xyz;
        vN=iNormal*n;
        vShade=uStatic?iShade.rgb*uShade:iShade.rgb;
    } else {
        gl_Position=uMVP*p;
        vP=(uModel*p).xyz;
        vN=mat3(uNormal)*n;
        vShade=uShade;
    }
#ifdef EXTENDED_DEPTH
    // Clip against the usual near plane. Test the far plane per fragment
    // instead of letting z round to w for vertices near the far boundary.
    gl_Position.z=gl_Position.w-2.0*uDepthRange.x;
#endif
#ifndef GL_ES
    newClip=gl_Position;
    oldClip=uTemporal==2 ? uPrevious*p : gl_Position;
#if !defined(TRE_WEB_CPU_SKIN) && !defined(TRE_CPU_SKINNING_ONLY)
    if(uTemporal==3){
        int index=4*gl_InstanceID;
        mat4 prev=mat4(texelFetch(uPalette,index),texelFetch(uPalette,index+1),
                       texelFetch(uPalette,index+2),texelFetch(uPalette,index+3));
        oldClip=prev*p;
    }
#endif
    gl_Position.xy+=gl_Position.w*uJitter;
#endif
    vUV=uUVBase+uUVScale*vec2(aUV.x,1.0-aUV.y);
    vLight=(uLightView*vec4(vP,1)).xyz;
}
)GLSL";

const char* FRAGMENT_SHADER_SRC=R"GLSL(#version 330 core
in vec2 vUV;
in vec3 vP, vN, vLight;
uniform sampler2D uTex, uNormals, uDepth, uFlux, uFacing;
uniform int uUseTex, uUseNormal, uPass, uFilter, uSamples;
flat in vec3 vShade;
flat in float vOpacity;
#ifdef EXTENDED_DEPTH
uniform vec3 uDepthRange; // near, 1/far, 1/log2(far/near)
#endif
uniform vec3 uSun, uSky, uGround;
uniform int uLightCount;
uniform vec4 uLightPositions[32],uLightPowers[32],uLightAxes[32];
uniform vec4 uLightTiles[32];
uniform vec2 uTileScale;
uniform float uSurfaceAlpha, uRadius, uBias, uStrength, uIndirect, uBounce;
uniform float uEmission, uSpecular, uGloss, uExposure, uNormalStrength;
uniform vec2 uAlphaRange;
uniform vec2 uShadowOffset;
uniform mat4 uLightView;
layout(location=0) out vec4 FragColor;
layout(location=1) out vec2 Facing;
#ifndef GL_ES
layout(location=2) out vec4 velocityDepth;
uniform vec3 uSurface,uIrradiance;
uniform int uTemporal,uUseORM;
uniform sampler2D uORM;
in vec4 oldClip,newClip;
vec3 materialFactors;

// Linear Cook-Torrance shading with GGX, Smith masking and Schlick Fresnel.
vec3 brdf(vec3 base,vec3 n,vec3 v,vec3 l){
    float metal=materialFactors.x, rough=max(.045,materialFactors.y);
    vec3 h=(l+v)*inversesqrt(max(dot(l+v,l+v),1e-12));
    float nv=max(dot(n,v),.0001),nl=max(dot(n,l),.0001),nh=max(dot(n,h),0.);
    float a2=rough*rough*rough*rough;
    float d=nh*nh*(a2-1.)+1.;
    float D=a2/max(3.14159265*d*d,1e-10);
    float k=(rough+1.)*(rough+1.)*.125;
    float G=nv*nl/((nv*(1.-k)+k)*(nl*(1.-k)+k));
    vec3 f0=mix(vec3(.04),base,metal);
    vec3 F=f0+(1.-f0)*pow(clamp(1.-dot(h,v),0.,1.),5.);
    return (1.-F)*(1.-metal)*base/3.14159265 + F*(D*G/(4.*nv*nl));
}

#endif
vec3 safeUnit(vec3 v) { return v*inversesqrt(max(dot(v,v),1e-20)); }

vec3 surfaceNormal(out vec3 face) {
    vec3 dx=dFdx(vP), dy=dFdy(vP);
    face=safeUnit(cross(dx,dy));
    vec3 n=dot(vN,vN)>1e-16 ? normalize(vN) : face;
    if (dot(n,face)<0.0) n=-n;
    if (uUseNormal==0) return n;
    // Derive the tangent frame in the original bottom-left UV space.
    vec2 tx=dFdx(vUV)*vec2(1,-1), ty=dFdy(vUV)*vec2(1,-1);
    float det=tx.x*ty.y-tx.y*ty.x;
    vec3 t=(dx*ty.y-dy*tx.y)*sign(det);
    t-=n*dot(n,t);
    if (abs(det)<1e-16 || dot(t,t)<1e-20) return n;
    t=normalize(t);
    vec3 b=cross(n,t)*sign(det);
    vec3 m=texture(uNormals,vUV).xyz*2.0-1.0;
    m.xy*=uNormalStrength;
    return safeUnit(t*m.x+b*m.y+n*max(m.z,0.001));
}

// Depth comparison with a separable tent filter. The bias follows texel
// size in world space, so changing shadow distance does not change its units.
float filteredVisibility(vec3 q,vec3 face,int radius) {
    float size=float(textureSize(uDepth,0).x);
    // Project each PCF tap onto the geometric receiver plane. Comparing all
    // taps to one depth would leave stripes on sloping or curved surfaces.
    vec2 slope=0.5*face.xy/max(face.z,0.04);
    float z=q.z-uBias*0.25/size;
    vec2 p=q.xy*size-0.5;
    vec2 center=floor(p+0.5);
    float sum=0.0, weight=0.0;
    for (int y=-radius; y<=radius; ++y)
    for (int x=-radius; x<=radius; ++x) {
        vec2 xy=center+vec2(x,y);
        // With one tap, a texel boundary must not zero the entire kernel.
        vec2 w=radius==0?vec2(1.0):max(vec2(0),float(radius)+0.5-abs(xy-p));
        float compare=z+dot(xy-p,slope)/size;
        // Clamp in the logical light volume before wrapping physical texels.
        vec2 uv=(clamp(xy,vec2(0),vec2(size-1.0))+0.5)/size;
        sum+=w.x*w.y*float(compare>textureLod(uDepth,fract(uv+uShadowOffset),0.0).r);
        weight+=w.x*w.y;
    }
    return 1.0-uStrength*sum/max(weight,0.001);
}

float visibility(vec3 q,vec3 face) {
    if (uStrength<=0.0) return 1.0;
    // Give the driver fixed loop bounds for the common 3x3 kernel.
    if (uFilter==1) return filteredVisibility(q,face,1);
    return filteredVisibility(q,face,uFilter);
}

// Single diffuse bounce from sunlit texels. The orthographic depth map
// reconstructs their positions in the light's coordinate system.
vec3 bounceTap(vec3 q,vec3 n,vec2 axis,float r,float size) {
    vec2 offset=axis*r*uBounce;
    vec2 uv=q.xy+offset/(2.0*uRadius);
    if (any(lessThan(uv,vec2(0))) || any(greaterThan(uv,vec2(1)))) return vec3(0);
    uv=(min(floor(uv*size),vec2(size-1.0))+0.5)/size;
    offset=(uv-q.xy)*(2.0*uRadius);
    uv=fract(uv+uShadowOffset);
    float depth=textureLod(uDepth,uv,0.0).r;
    if (depth>=1.0) return vec3(0);
    vec3 delta=vec3(offset,(q.z-depth)*4.0*uRadius);
    float d2=dot(delta,delta);
    if (d2>=uBounce*uBounce) return vec3(0);
    vec3 dir=safeUnit(delta);
    float incoming=max(0.0,dot(n,dir)-0.04);
    if (incoming<=0.0) return vec3(0);
    vec2 xy=textureLod(uFacing,uv,0.0).rg*2.0-1.0;
    vec3 facing=vec3(xy,sqrt(max(0.0,1.0-dot(xy,xy))));
    float outgoing=max(0.0,-dot(facing,dir)-0.04);
    float falloff=max(0.0,1.0-d2/(uBounce*uBounce));
    return textureLod(uFlux,uv,0.0).rgb*incoming*outgoing*falloff*2.0*r/(d2+0.02*uBounce*uBounce);
}

vec3 sampleBounce(vec3 q,vec3 n,int samples) {
    vec3 result=vec3(0);
    if (uIndirect<=0.0) return result;

    float size=float(textureSize(uDepth,0).x);
    vec2 axis=vec2(1,0);
    for (int i=0;i<samples;++i) {
        float r=(float(i)+0.5)/float(samples);
        axis=mat2(-0.737369,0.67549,-0.67549,-0.737369)*axis;
        result+=bounceTap(q,n,axis,r,size);
    }
    return result*(uIndirect*uBounce*uBounce/float(samples));
}

vec3 bounce(vec3 q,vec3 n) {
    // Keep fixed bounds on the default and low-bandwidth paths.
    if (uSamples==12) return sampleBounce(q,n,12);
    if (uSamples==4) return sampleBounce(q,n,4);
    return sampleBounce(q,n,uSamples);
}

void main(){
#ifdef EXTENDED_DEPTH
    // Reciprocal clip W interpolates correctly even across a large tilted
    // triangle. Preserve perspective UVs and reserve 1.0 for cleared pixels.
    if (gl_FragCoord.w<uDepthRange.y) discard;
#endif
#ifdef OPAQUE
    if (uPass==3) return;
#endif
    vec4 color=vec4(vShade,uSurfaceAlpha*vOpacity);
    if (uUseTex!=0) color*=texture(uTex,vUV);
#ifndef OPAQUE
    if (uPass==3) {
        if (color.a<=uAlphaRange.x || color.a>uAlphaRange.y) discard;
        return;
    }
#endif
    vec3 face=vec3(0);
    vec3 normal=uPass==0 ? vec3(0) : surfaceNormal(face);
#ifndef OPAQUE
    if (color.a<=uAlphaRange.x || color.a>uAlphaRange.y) discard;
#endif
#ifdef EXTENDED_DEPTH
    // Fully discarded texels never need a logarithm.
    gl_FragDepth=clamp(-log2(gl_FragCoord.w*uDepthRange.x)*uDepthRange.z,0.0,0.99999988);
#endif
#ifndef GL_ES
    materialFactors=uSurface;
    if(uUseORM!=0)materialFactors*=texture(uORM,vUV).bgr;
    velocityDepth=vec4(0);
    if(uTemporal!=0){
        bool known=uTemporal>=2 && oldClip.w>.0001;
        vec2 motion=known?.5*(newClip.xy/newClip.w-oldClip.xy/oldClip.w):vec2(0);
        // Log eye depth keeps precision over the long-range projection.
        // A negative roughness marks pixels that need an optical estimate.
        float rough=materialFactors.x>=0.?materialFactors.y:.45;
        velocityDepth=vec4(motion,log2(1.+newClip.w),(known?1.:-1.)*(1.+rough));
    }
#endif
    if (uPass==0) { FragColor=color; return; }
    vec3 n=mat3(uLightView)*normal;
    vec3 albedo=pow(max(color.rgb,vec3(0)),vec3(2.2));
    if (uPass==1) {
        FragColor=vec4(albedo*max(n.z,0.0),1.0);
        Facing=n.xy*0.5+0.5;
        return;
    }
    vec3 q=vLight*vec3(0.5,0.5,-0.25)/uRadius+0.5;
    float edge=max(max(abs(q.x-0.5),abs(q.y-0.5)),abs(q.z-0.5));
    float fade=1.0-smoothstep(0.44,0.5,edge);
    float light=1.0;
    vec3 indirect=vec3(0);
    if (fade>0.0) {
        vec3 geometric=mat3(uLightView)*face;
        if (n.z>0.0) light=mix(1.0,visibility(q,geometric),fade);
        if(uIndirect>0.0)indirect=bounce(q,n)*fade;
    }
    float spec=0.0;
    if(uSpecular>0.0){
        vec3 view=mat3(uLightView)*safeUnit(-vP);
        spec=pow(max(0.0,dot(n,safeUnit(view+vec3(0,0,1)))),uGloss)*uSpecular;
    }
    vec3 ambient=mix(uGround,uSky,normal.y*0.5+0.5);
    vec3 rgb=albedo*(vec3(uEmission)+ambient+uSun*indirect)+(albedo+vec3(spec))*uSun*light*max(n.z,0.0);
#ifndef GL_ES
    vec3 viewDir=safeUnit(-vP);
    if(materialFactors.x>=0.){
        vec3 diffuse=albedo*(1.-materialFactors.x);
        vec3 sunDir=transpose(mat3(uLightView))*vec3(0,0,1);
        rgb=albedo*uEmission+diffuse*(ambient+uSun*indirect+uIrradiance)*materialFactors.z+
            brdf(albedo,normal,viewDir,sunDir)*uSun*light*max(n.z,0.);
    }else rgb+=albedo*uIrradiance;
#endif
    uint mask=0xffffffffu;
    if(uLightCount>0 && uTileScale.x>0.0){
        ivec2 cell=clamp(ivec2(gl_FragCoord.xy*uTileScale),ivec2(0),ivec2(7));
        int tile=cell.x+8*cell.y;
        vec4 pair=uLightTiles[tile/2];
        vec2 halves=tile%2==0?pair.xy:pair.zw;
        mask=uint(halves.x)|(uint(halves.y)<<16u);
    }
    for(int i=0;i<uLightCount && mask!=0u;++i){
        bool activeLight=(mask&1u)!=0u;
        mask>>=1u;
        if(!activeLight)continue;
        vec3 delta=uLightPositions[i].xyz-vP;
        float d2=dot(delta,delta);
        float weight=1.0-d2*uLightPositions[i].w;
        if(weight<=0.0)continue;
        vec3 dir=delta*inversesqrt(max(d2,1e-20));
        float lambert=dot(normal,dir);
        if(lambert<=0.0)continue;
        float falloff=weight*weight;
        if(uLightPowers[i].w>=-1.0){
            float cosine=dot(-dir,uLightAxes[i].xyz);
            falloff*=smoothstep(uLightPowers[i].w,uLightAxes[i].w,cosine);
        }
        float highlight=0.0;
        if(uSpecular>0.0)
            highlight=pow(max(0.0,dot(normal,safeUnit(dir+safeUnit(-vP)))),uGloss)*uSpecular;
#ifndef GL_ES
        vec3 response=materialFactors.x<0.?albedo+vec3(highlight):brdf(albedo,normal,viewDir,dir);
        rgb+=response*uLightPowers[i].rgb*(lambert*falloff);
#else
        rgb+=(albedo+vec3(highlight))*uLightPowers[i].rgb*(lambert*falloff);
#endif
    }
    FragColor=vec4(pow(max(vec3(0),rgb*uExposure),vec3(1.0/2.2)),color.a);
}
)GLSL";
