#pragma once
namespace effects {
constexpr const char* vertex=R"GLSL(#version 330 core
out vec2 uv;
void main() {
    vec2 corner=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    uv=corner;
    gl_Position=vec4(corner*2.0-1.0,0.0,1.0);
}
)GLSL";

constexpr const char* common=R"GLSL(#version 330 core
in vec2 uv;
layout(location=0) out vec4 outputColor;
uniform sampler2D scene, depthMap, sourceImage;
uniform vec2 resolution;
uniform float time, strength;
uniform vec3 params;
uniform vec3 depthRange; // near, far, log2(far/near) or zero
uniform vec3 focus;      // distance, transition width, maximum blur radius
uniform float blur;

float cameraDepth(vec2 coord) {
    float d=texture(depthMap,coord).r;
    if (depthRange.z>0.0) return depthRange.x*exp2(d*depthRange.z);
    return depthRange.x/((1.0-d)+d*(depthRange.x/depthRange.y));
}

vec3 softened(vec2 axis) {
    vec3 center=texture(sourceImage,uv).rgb;
    float radius=blur;
    if (focus.x>0.0) {
        float delta=abs(cameraDepth(uv)-focus.x);
        radius=max(radius,focus.z*smoothstep(0.0,focus.y,delta));
    }
    if (radius<=0.0) return center;
    // Pair adjacent Gaussian taps into a single bilinear fetch on each side.
    vec2 stepUV=axis/resolution;
    float sigma=max(0.5,radius*0.45);
    float scale=-0.5/(sigma*sigma);
    vec3 sum=center;
    float total=1.0;
    for (float i=1.0;i<=ceil(radius);i+=2.0) {
        float a=exp(i*i*scale)*min(radius+1.0-i,1.0);
        float b=exp((i+1.0)*(i+1.0)*scale)*clamp(radius-i,0.0,1.0);
        float w=a+b;
        vec2 offset=stepUV*(i+b/max(w,1e-8));
        sum+=w*(texture(sourceImage,uv-offset).rgb+texture(sourceImage,uv+offset).rgb);
        total+=2.0*w;
    }
    return sum/total;
}
)GLSL";

constexpr const char* horizontal=R"GLSL(
void main() {
    outputColor=vec4(softened(vec2(1,0)),1);
}
)GLSL";

constexpr const char* composite=R"GLSL(
uniform vec3 grade; // exposure multiplier, brightness, contrast
uniform vec3 tone;  // saturation, reciprocal gamma, vignette
uniform int preset;

vec3 filterColor(vec3 color,vec2 coord);
void main() {
    vec3 c=softened(vec2(0,1));
    c=(c*grade.x+grade.y-0.5)*grade.z+0.5;
    c=mix(vec3(dot(c,vec3(0.2126,0.7152,0.0722))),c,tone.x);
    c=clamp(c,0.0,1.0);
    if (tone.y!=1.0) c=pow(c,vec3(tone.y));
    if (strength>0.0) c=mix(c,filterColor(c,uv),strength);
    vec2 edge=uv*2.0-1.0;
    c*=1.0-tone.z*smoothstep(0.25,1.8,dot(edge,edge));
    outputColor=vec4(c,1.0);
    // Preserve depth for a game that draws another model after its HUD.
    gl_FragDepth=texture(depthMap,uv).r;
}
#line 1
)GLSL";

constexpr const char* builtins=R"GLSL(
vec3 filterColor(vec3 color,vec2 coord) {
    float luma=dot(color,vec3(0.2126,0.7152,0.0722));
    if (preset==1) return vec3(luma);
    if (preset==2) return min(vec3(1.0),vec3(dot(color,vec3(.393,.769,.189)),
                                             dot(color,vec3(.349,.686,.168)),
                                             dot(color,vec3(.272,.534,.131))));
    if (preset==3) return 1.0-color;
    if (preset==4) return color*vec3(1.12,1.02,.85);
    if (preset==5) return color*vec3(.85,1.02,1.12);
    if (preset==6) return vec3(smoothstep(.18,.82,luma));
    return color;
}
)GLSL";
} // namespace effects
