#pragma once
#include "CameraShaders.h"
#include <filesystem>
#include <fstream>

// GPU resources use the same context as the model and HUD pipelines.
namespace effects {
constexpr std::array<const char*,7> presets={"none","grayscale","sepia","invert","warm","cool","noir"};

struct Program {
    std::string path;
    GLuint id=0;
    GLint resolution, time, params, depthRange, focus, blur, grade, tone, preset, strength;

    Program(const std::string& body,const std::string& file={}) : path(file) {
        std::string fragment=std::string(common)+body;
        id=Pipeline::makeProgram(vertex,fragment.c_str());
        auto uniform=[&](const char* name) { return gl.GetUniformLocation(id,name); };
        gl.UseProgram(id);
        gl.Uniform1i(uniform("scene"),0);
        gl.Uniform1i(uniform("depthMap"),1);
        gl.Uniform1i(uniform("sourceImage"),2);
        resolution=uniform("resolution");
        time=uniform("time");
        params=uniform("params");
        depthRange=uniform("depthRange");
        focus=uniform("focus");
        blur=uniform("blur");
        grade=uniform("grade");
        tone=uniform("tone");
        preset=uniform("preset");
        strength=uniform("strength");
    }
    Program(const Program&)=delete;
    Program& operator=(const Program&)=delete;
    ~Program() { if (g_glAlive && id) gl.DeleteProgram(id); }

    void draw(const Settings& s, GLuint input) const {
        gl.UseProgram(id);
        bindTexture(2,input);
        gl.Uniform2f(resolution,float(w_x),float(w_y));
        gl.Uniform1f(time,SDL_GetTicks()*0.001f);
        gl.Uniform3f(params,s.params[0],s.params[1],s.params[2]);
        double farPlane=g_camera.renderDepth;
        float logRange=farPlane>Camera::defaultRenderDepth ?
            float(std::log2(farPlane)-std::log2(Camera::nearPlane)) : 0.f;
        gl.Uniform3f(depthRange,float(Camera::nearPlane),float(farPlane),logRange);
        gl.Uniform3f(focus,s.distance,s.range,s.defocus);
        gl.Uniform1f(blur,s.blur);
        gl.Uniform3f(grade,std::exp2(s.exposure),s.brightness,s.contrast);
        gl.Uniform3f(tone,s.saturation,1.f/s.gamma,s.vignette);
        gl.Uniform1i(preset,s.preset);
        gl.Uniform1f(strength,s.preset || s.custom ? s.strength : 0.f);
        glDrawArrays(GL_TRIANGLES,0,3);
        ++stats.cameraPasses;
    }
};

std::unique_ptr<Program> standard, blurPass;

void begin() {
    frame.stage=Frame::Direct;
    const auto& s=g_camera.effects;
    if(offscreenAlphaCapture && s.enabled())
        throw py::value_error("TRE transparent capture does not support camera effects.");
    if (!s.enabled()) {
        frame.settings.custom.reset();
        return;
    }
    if (!s.custom && !standard) standard=std::make_unique<Program>(std::string(composite)+builtins);
    frame.raw.resize(w_x,w_y,RenderTarget::CameraImage);
    if (s.soften()) {
        if (!blurPass) blurPass=std::make_unique<Program>(horizontal);
        frame.horizontal.resize(w_x,w_y,RenderTarget::BlurImage);
    }
    frame.settings=s;
    frame.stage=Frame::Capturing;
}

void finish(bool overlay) {
    const auto& s=frame.settings;
    if (frame.stage==Frame::Direct || (overlay && s.includeHud)) return;
    if (frame.stage==Frame::Preview) {
        if (overlay) frame.stage=Frame::Direct;
        return;
    }
    frame.stage=overlay ? Frame::Direct : Frame::Preview;
    glPolygonMode(GL_FRONT_AND_BACK,GL_FILL);
    gl.BindVertexArray(g_hudQuad.vao);
    bindTexture(0,frame.raw.color);
    bindTexture(1,frame.raw.depth);
    glDepthFunc(GL_ALWAYS);
    GLuint input=frame.raw.color;
    if (s.soften()) {
        frame.horizontal.bind();
        blurPass->draw(s,input);
        input=frame.horizontal.color;
    }
    bindScene();
    const Program& pass=s.custom ? *s.custom : *standard;
    pass.draw(s,input);
    glDepthFunc(GL_LESS);
    bindTexture(2,0);
    bindTexture(1,0);
    bindTexture(0,0);
    gl.BindVertexArray(0);
    glPolygonMode(GL_FRONT_AND_BACK,g_wireframe?GL_LINE:GL_FILL);
}

void shutdown() {
    frame.destroy();
    blurPass.reset();
    standard.reset();
}

float checked(float value,float low,float high,const char* name) {
    if (!(value>=low && value<=high)) {
        std::ostringstream msg;
        msg<<"TRE camera."<<name<<" must be finite and in ["<<low<<", "<<high<<"].";
        throw py::value_error(msg.str().c_str());
    }
    return value;
}

void loadFilter(Camera& c,const std::string& path,float strength) {
    requireGL();
    checked(strength,0,1,"loadFilter() strength");
    if (path.empty() || path.find('\0')!=std::string::npos)
        throw py::value_error("TRE camera.loadFilter() needs a GLSL file path.");
    std::ifstream input(std::filesystem::u8path(path),std::ios::binary);
    if (!input) throw std::runtime_error("TRE camera.loadFilter() cannot open "+path);
    constexpr std::size_t limit=256*1024;
    std::string source(limit+1,'\0');
    input.read(source.data(),std::streamsize(source.size()));
    source.resize(std::size_t(input.gcount()));
    if (input.bad() || source.empty() || source.size()>limit || source.find('\0')!=std::string::npos)
        throw std::runtime_error("TRE camera.loadFilter() needs nonempty GLSL text up to 256 KiB: "+path);
    if (source.compare(0,3,"\xEF\xBB\xBF")==0) source.erase(0,3);
    // Compile before committing. A bad live edit must leave the old filter intact.
    try {
        c.effects.custom=std::make_shared<Program>(std::string(composite)+source,path);
    } catch (const std::runtime_error& e) {
        throw std::runtime_error("TRE camera.loadFilter() "+path+" (expected vec3 filterColor(vec3, vec2)): "+e.what());
    }
    c.effects.preset=0;
    c.effects.strength=strength;
}

void bind(py::class_<Camera>& camera) {
    auto scalar=[&](const char* name,float Settings::*field,float low,float high) {
        camera.def(name,[field](const Camera& c){ return c.effects.*field; })
              .def(name,[=](Camera& c,float value){
                  c.effects.*field=checked(value,low,high,name);
              },py::arg("value"));
    };
    scalar("blur",&Settings::blur,0,32);
    scalar("brightness",&Settings::brightness,-1,1);
    scalar("exposure",&Settings::exposure,-8,8);
    scalar("contrast",&Settings::contrast,0,4);
    scalar("saturation",&Settings::saturation,0,4);
    scalar("gamma",&Settings::gamma,0.1f,4);
    scalar("vignette",&Settings::vignette,0,1);
    scalar("filterStrength",&Settings::strength,0,1);

    camera.def("zoom",[](const Camera& c){ return c.zoom; })
          .def("zoom",[](Camera& c,float factor){
              c.zoom=checked(factor,0.01f,100.f,"zoom()");
              c.dirty=true;
          },py::arg("factor"))
          .def("focus",[](const Camera& c) {
              const auto& s=c.effects;
              return std::make_tuple(s.distance,s.range,s.defocus);
          })
          .def("focus",[](Camera& c,float distance,float range,float blur) {
              if (!std::isfinite(distance) || distance<0 || !std::isfinite(range) || range<=0)
                  throw py::value_error("TRE camera.focus() needs finite distance >= 0 and range > 0.");
              checked(blur,0,32,"focus() blur");
              c.effects.distance=distance;
              c.effects.range=range;
              c.effects.defocus=blur;
          },py::arg("distance"),py::arg("range")=2.f,py::arg("blur")=6.f)
          .def("filter",[](const Camera& c)->std::string {
              if (c.effects.custom) return c.effects.custom->path;
              return presets[c.effects.preset];
          })
          .def("filter",[](Camera& c,const std::string& name,float strength) {
              auto i=std::find(presets.begin(),presets.end(),name);
              if (i==presets.end())
                  throw py::value_error("TRE camera.filter() accepts none, grayscale, sepia, invert, warm, cool or noir. Use loadFilter() for a GLSL file.");
              c.effects.strength=checked(strength,0,1,"filter() strength");
              c.effects.preset=int(i-presets.begin());
              c.effects.custom.reset();
          },py::arg("name"),py::arg("strength")=1.f)
          .def("loadFilter",&loadFilter,py::arg("path"),py::arg("strength")=1.f)
          .def("filterParams",[](const Camera& c) {
              const auto& p=c.effects.params;
              return std::make_tuple(p[0],p[1],p[2]);
          })
          .def("filterParams",[](Camera& c,float x,float y,float z) {
              if (!std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z))
                  throw py::value_error("TRE camera.filterParams() needs finite values.");
              c.effects.params={x,y,z};
          },py::arg("x"),py::arg("y")=0.f,py::arg("z")=0.f)
          .def("includeHud",[](const Camera& c){ return c.effects.includeHud; })
          .def("includeHud",[](Camera& c,bool on){ c.effects.includeHud=on; },py::arg("on"))
          .def("resetEffects",[](Camera& c){
              c.effects={};
              c.zoom=1;
              c.dirty=true;
          });
}
} // namespace effects
