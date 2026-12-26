#pragma once
#include "ReflectionMath.h"
// A render view and a distinct completed image. Never sample the color
// attachment being drawn into, even if the callback uses its own TextureSource.
// Transparent HUD targets accumulate premultiplied RGB + source-over alpha.
// Convert back to the straight-alpha texture convention during publication.
GLuint alphaCaptureProgram=0;
void releaseAlphaCaptureProgram(){
    if(alphaCaptureProgram && g_context)gl.DeleteProgram(alphaCaptureProgram);
    alphaCaptureProgram=0;
}
void publishAlphaCapture(const RenderTarget& source,const RenderTarget& dest){
    if(!alphaCaptureProgram){
        alphaCaptureProgram=Pipeline::makeProgram(
            R"GLSL(#version 330 core
out vec2 uv;
void main(){
    vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    gl_Position=vec4(p*2.0-1.0,0,1);
    uv=vec2(p.x,1.0-p.y);
}
)GLSL",
            R"GLSL(#version 330 core
uniform sampler2D uImage;
in vec2 uv;
out vec4 color;
void main(){
    vec4 p=texture(uImage,uv);
    color=vec4(p.a>0.0?clamp(p.rgb/p.a,vec3(0),vec3(1)):vec3(0),p.a);
}
)GLSL");
        gl.UseProgram(alphaCaptureProgram);
        gl.Uniform1i(gl.GetUniformLocation(alphaCaptureProgram,"uImage"),0);
    }
    dest.bind();
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_BLEND);
    glPolygonMode(GL_FRONT_AND_BACK,GL_FILL);
    gl.UseProgram(alphaCaptureProgram);
    gl.BindVertexArray(g_hudQuad.vao);
    gl.ActiveTexture(GL_TEXTURE0);
    gl.BindSampler(0,0);
    glBindTexture(GL_TEXTURE_2D,source.color);
    glDrawArrays(GL_TRIANGLES,0,3);
    glBindTexture(GL_TEXTURE_2D,0);
    gl.BindVertexArray(0);
}
struct RenderTexture;
std::unordered_set<RenderTexture*> offscreenViews;
Camera* offscreenSavedCamera=nullptr;
struct RenderTexture:Canvas,std::enable_shared_from_this<RenderTexture> {
    Camera camera;
    RenderTarget surface,output;
    effects::Frame effectFrame;

    RenderTexture(){offscreenViews.insert(this);}
    ~RenderTexture() override {
        offscreenViews.erase(this);
        release();
    }
    void release(){
        if(g_glAlive){
            surface.destroy();
            output.destroy();
            effectFrame.destroy();
        }else{
            surface={};output={};effectFrame={};
        }
        camera.link.reset();
        camera.effects={};
    }
    void unload() override {
        requireWindowView("RenderTexture.unload()");
        release();
        Canvas::unload();
    }

    // Allocate a color-only FBO and transfer its texture ownership to a
    // LiveFrame. The FBO may be deleted independently of the image snapshot.
    static std::shared_ptr<LiveFrame> makeOutput(RenderTarget& next,int w,int h){
        GLint read=0,draw=0,viewport[4]{};
        glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING,&read);
        glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING,&draw);
        glGetIntegerv(GL_VIEWPORT,viewport);
        auto restore=[&](){
            gl.BindFramebuffer(GL_READ_FRAMEBUFFER,GLuint(read));
            gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER,GLuint(draw));
            glViewport(viewport[0],viewport[1],viewport[2],viewport[3]);
        };
        try{
            next.resize(w,h,RenderTarget::BlurImage);
            auto result=std::make_shared<LiveFrame>();
            next.bind();
            glClearColor(0,0,0,1);
            glClear(GL_COLOR_BUFFER_BIT);
            restore();
            if(glGetError()!=GL_NO_ERROR)
                throw std::runtime_error("TRE could not initialize render texture.");
            result->id=next.color;
            result->revision=++nextRevision;
            next.color=0;
            return result;
        }catch(...){
            restore();
            next.destroy();
            throw;
        }
    }
    void resize(int w,int h){
        checkTextureThread();
        check();
        requireWindowView("RenderTexture.resize()");
        if(w==width && h==height && surface.fbo && output.fbo)return;
        RenderTarget nextSurface,nextOutput;
        std::shared_ptr<LiveFrame> next;
        try{
            nextSurface.resize(w,h,RenderTarget::Scene);
            next=makeOutput(nextOutput,w,h);
        }catch(...){
            nextSurface.destroy();
            nextOutput.destroy();
            throw;
        }
        surface.destroy();
        output.destroy();
        effectFrame.destroy();
        surface=nextSurface;
        output=nextOutput;
        image=std::move(next);
        width=w;height=h;
        camera.dirty=true;
    }
    void publishView(bool transparent,bool flipX){
        // Queued submissions retain LiveFrame snapshots. They have normally
        // already been flushed here; allocate a fresh image if one survives.
        RenderTarget replacement;
        std::shared_ptr<LiveFrame> next;
        if(!image.unique())next=makeOutput(replacement,w_x,w_y);
        auto& dest=next?replacement:output;
        while(glGetError()!=GL_NO_ERROR){}
        try{
            if(transparent)publishAlphaCapture(sceneTarget,dest);
            else{
                gl.BindFramebuffer(GL_READ_FRAMEBUFFER,sceneTarget.fbo);
                gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER,dest.fbo);
                // Engine asset images store their first row at the lowest texture Y.
                // Invert the FBO image once on the GPU so HUD/Model UVs stay unchanged.
                gl.BlitFramebuffer(0,0,w_x,w_y,flipX?w_x:0,w_y,flipX?0:w_x,0,GL_COLOR_BUFFER_BIT,GL_NEAREST);
            }
            gl.BindFramebuffer(GL_FRAMEBUFFER,sceneTarget.fbo);
            if(glGetError()!=GL_NO_ERROR)
                throw std::runtime_error("TRE render texture publication failed.");
        }catch(...){
            gl.BindFramebuffer(GL_FRAMEBUFFER,sceneTarget.fbo);
            replacement.destroy();
            throw;
        }
        if(next){
            output.destroy();
            output=replacement;
            image=std::move(next);
        }
        image->revision=++nextRevision;
    }
    template<class Draw>
    void captureDraw(Draw&& draw,Color background,bool transparent,const Camera* alternate,bool flipX){
        checkTextureThread();
        check();
        requireWindowView("RenderTexture.capture()");
        background=checkColor(background);

        // Existing window draws retain the old completed image and camera.
        // Drain those draws first before installing the private framebuffer.
        finishLayers();
        effects::finish();
        Camera savedCamera=g_camera;
        const auto savedProjection=g_proj;
        const auto savedBackground=g_windowColor;
        const auto savedStage=g_frameStage;
        const auto savedShake=cameraShake;
        const int savedWidth=w_x,savedHeight=w_y;
        std::swap(surface,sceneTarget);
        std::swap(effectFrame,effects::frame);
        offscreenCaptureActive=true;
        offscreenAlphaCapture=transparent;
        offscreenSavedCamera=&savedCamera;
        g_camera=alternate?*alternate:camera;
        g_camera.dirty=true;
        g_windowColor=background;
        cameraShake={};
        w_x=width;
        w_y=height;
        g_frameStage=FrameStage::Pending;
        view.active=false;
        shadows.valid=false;
        effects::frame.stage=effects::Frame::Direct;
        bindScene();

        auto restore=[&]() {
            // Drop any partial queue left by a failed drawing callback. Reset
            // the view-dependent shadow cache and GL state before reactivation.
            hudItems.clear();
            resetHudMaskBatch();
            hudTexture=hudSampler=0;
            for(auto& layer:layers)layer.clear();
            scene.clear();
            view={};
            shadows.current.clear();
            shadows.valid=false;
            backgroundDraw=false;
            std::swap(surface,sceneTarget);
            std::swap(effectFrame,effects::frame);
            g_camera=std::move(savedCamera);
            g_proj=savedProjection;
            g_windowColor=savedBackground;
            g_frameStage=savedStage;
            cameraShake=savedShake;
            w_x=savedWidth;w_y=savedHeight;
            offscreenSavedCamera=nullptr;
            offscreenCaptureActive=false;
            offscreenAlphaCapture=false;
            bindScene();
            glDisable(GL_SCISSOR_TEST);
            glDisable(GL_BLEND);
            glEnable(GL_DEPTH_TEST);
            glDepthFunc(GL_LESS);
            glDepthMask(GL_TRUE);
            glDepthRange(0,1);
            gl.BindVertexArray(0);
            gl.BindSampler(0,0);
            gl.ActiveTexture(GL_TEXTURE0);
            glPolygonMode(GL_FRONT_AND_BACK,g_wireframe?GL_LINE:GL_FILL);
        };
        try{
            draw();
            clearFrame();
            finishLayers();
            effects::finish();
            publishView(transparent,flipX);
            if(!alternate)camera=g_camera;
        }catch(...){
            restore();
            throw;
        }
        restore();
    }
    void captureView(py::handle draw,Color background,bool transparent,const Camera* alternate,bool flipX){
        checkTextureThread();
        check();
        requireWindowView("RenderTexture.capture()");
        if(!PyCallable_Check(draw.ptr()))
            throw py::type_error("TRE RenderTexture.capture() expects a drawing callback.");
        captureDraw([&](){py::borrow<py::object>(draw)();},background,transparent,alternate,flipX);
    }

    // Composite complete image layers on GPU, not individual scene models.
    // Snapshot each source (including this target's previous completed image)
    // before installing the private render view. The result is straight-alpha.
    void composite(const std::vector<std::shared_ptr<Canvas>>& sources,
                   const std::optional<std::vector<double>>& opacities,
                   const std::optional<std::vector<py::object>>& masks,
                   const std::optional<std::vector<bool>>& invert,
                   const std::string& mode,bool smooth){
        checkTextureThread();
        check();
        requireWindowView("RenderTexture.composite()");
        const auto count=sources.size();
        if((opacities && opacities->size()!=count) ||
           (masks && masks->size()!=count) || (invert && invert->size()!=count))
            throw py::value_error("TRE RenderTexture.composite() expects one opacity, mask and invert entry per layer when supplied.");
        if(mode!="alpha" && mode!="luminance")
            throw py::value_error("TRE composite mask mode must be alpha or luminance.");
        std::vector<Hud_set> snapshots;
        snapshots.reserve(count);
        auto validate=[](const std::shared_ptr<Canvas>& source){
            if(!source)throw py::type_error("TRE composite layers and masks must be TextureSource objects.");
            source->check();
            if(!source->image || !source->image->id || source->width<=0 || source->height<=0)
                throw std::runtime_error("TRE composite source has no completed image.");
        };
        for(std::size_t i=0;i<count;++i){
            const auto& source=sources[i];
            validate(source);
            Hud_set h;
            h.size={double(width),double(height)};
            h.imgW=source->width;h.imgH=source->height;
            h.sourceRect=source->rect;
            h.storage=source->image;
            h.texture=h.storage->id;
            h.smooth=smooth;
            h.opacity=opacities?hudOpacity((*opacities)[i]):1.f;
            if(masks && !(*masks)[i].is_none()){
                auto mask=liveSource((*masks)[i]);
                validate(mask);
                h.maskStorage=mask->image;
                h.maskRect=mask->rect;
                h.maskMode=(mode=="alpha"?1:2)+(invert && (*invert)[i]?2:0);
            }else if(invert && (*invert)[i])
                throw py::value_error("TRE cannot invert a composite layer without a mask.");
            snapshots.push_back(std::move(h));
        }
        // A neutral alternate camera avoids target-specific camera effects and
        // preserves the regular camera/capture configuration of this target.
        const Camera neutral{};
        captureDraw([&](){
            for(const auto& h:snapshots)drawHud(h,true);
        },Color{0,0,0},true,&neutral,false);
    }
    void capture(py::handle draw,Color background,bool transparent){
        captureView(draw,background,transparent,nullptr,false);
    }
    void captureReflection(phys::Vec point,phys::Vec normal,py::handle draw,Color background){
        checkTextureThread();
        check();
        requireWindowView("RenderTexture.captureReflection()");
        g_camera.follow();
        Camera mirrored=g_camera;
        // Match the real view: camera shake is a rendered camera translation.
        mirrored.pos[0]+=cameraShake[0];
        mirrored.pos[1]+=cameraShake[1];
        blue::reflection::Plane mirror(point,normal);
        if(std::abs(mirror.distance(mirrored.pos))<=1e-9)
            throw py::value_error("TRE reflection camera must not lie on the mirror plane.");
        mirrored.pos=mirror.reflectPoint(mirrored.pos);
        Camera::Angles angles{mirrored.yaw,mirrored.pitch,mirrored.roll};
        auto orientation=Camera::orientation(mirror.cameraBasis(Camera::basis(angles)),angles);
        mirrored.yaw=orientation[0];
        mirrored.pitch=orientation[1];
        mirrored.roll=orientation[2];
        mirrored.freeRotation=true;
        mirrored.link.reset();
        mirrored.effects=camera.effects; // independent target effects; no double application of the main view filter
        mirrored.dirty=true;
        // Alternate cameras never write back to the target's ordinary saved
        // camera, even if callback logic changes tre.camera.
        captureView(draw,background,false,&mirrored,true);
    }
};
template<class F> void eachOffscreenCamera(F&& apply){
    for(auto* target:offscreenViews)
        if(!target->closed)apply(target->camera);
}
void verifyOffscreenCameraLinks(){
    if(offscreenSavedCamera && offscreenSavedCamera->link)
        validateCameraTarget(offscreenSavedCamera->link->target.lock());
    eachOffscreenCamera([](Camera& c){if(c.link)validateCameraTarget(c.link->target.lock());});
}
// A handle changes the target's persistent camera instead of exposing a raw
// Camera& that could remain alive after its owner has been released. During
// capture, tre.camera is the live transactional state; prevent this handle
// from editing a stale snapshot (or another view) inside a callback.
struct RenderCamera {
    std::weak_ptr<RenderTexture> owner;
    std::shared_ptr<RenderTexture> target() const {
        checkTextureThread();
        requireWindowView("RenderCamera access");
        auto view=owner.lock();
        if(!view)throw std::runtime_error("TRE RenderCamera target no longer exists.");
        view->check();
        return view;
    }
};
void bindRenderCamera(py::module_& m){
    py::class_<RenderCamera>(m,"RenderCamera")
        .def("pos",[](const RenderCamera& handle){
            auto view=handle.target();
            view->camera.follow();
            return vectorTuple(view->camera.pos);
        })
        .def("pos",[](const RenderCamera& handle,double x,double y,double z){
            auto view=handle.target();
            view->camera.pos=finiteValues<3>({x,y,z},"RenderCamera.pos()");
        },py::arg("x"),py::arg("y"),py::arg("z"))
        .def("pos",[](const RenderCamera& handle,phys::Vec p){
            auto view=handle.target();
            view->camera.pos=finiteValues(p,"RenderCamera.pos()");
        },py::arg("xyz"))
        .def("rotation",[](const RenderCamera& handle){
            auto view=handle.target();
            auto& c=view->camera;
            c.follow();
            return std::make_tuple(wrapAngle(c.yaw),wrapAngle(c.pitch),wrapAngle(c.roll));
        })
        .def("rotation",[](const RenderCamera& handle,double yaw,double pitch,double roll,bool free){
            auto view=handle.target();
            auto& c=view->camera;
            double y=checkAngle(yaw,"yaw"),p=checkAngle(pitch,"pitch"),r=checkAngle(roll,"roll");
            if(!free && r!=0)throw py::value_error("TRE RenderCamera.rotation() roll requires free=True.");
            c.freeRotation=free;
            c.setControls({float(y),free?float(p):Camera::limitedPitch(p>180?p-360:p),float(r)});
        },py::arg("yaw"),py::arg("pitch"),py::arg("roll")=0.,py::arg("free")=false)
        .def("rotate",[](const RenderCamera& handle,double yaw,double pitch,double roll,bool free){
            auto view=handle.target();
            view->camera.rotate(checkTurn(yaw,"yaw"),checkTurn(pitch,"pitch"),checkTurn(roll,"roll"),free);
        },py::arg("yaw")=0.,py::arg("pitch")=0.,py::arg("roll")=0.,py::arg("free")=false)
        .def("fov",[](const RenderCamera& handle){
            return handle.target()->camera.fov;
        })
        .def("fov",[](const RenderCamera& handle,double degrees){
            auto view=handle.target();
            if(!(float(degrees)>0.f && float(degrees)<180.f && std::isfinite(1.f/float(degrees))))
                throw py::value_error("TRE RenderCamera.fov() needs a number greater than 0 and less than 180.");
            view->camera.fov=float(degrees);
            view->camera.dirty=true;
        },py::arg("degrees"));
}
void bindOffscreen(py::module_& m){
    bindRenderCamera(m);
    py::class_<RenderTexture,Canvas>(m,"RenderTexture")
        .def("camera",[](RenderTexture& target){
            checkTextureThread();
            requireWindowView("RenderTexture.camera()");
            target.check();
            return RenderCamera{target.shared_from_this()};
        }, "Return a persistent camera handle. Use tre.camera inside capture callbacks.")
        .def("capture",&RenderTexture::capture,py::arg("draw"),py::arg("background")=Color{0,0,0},py::arg("transparent")=false)
        .def("composite",&RenderTexture::composite,py::arg("layers"),py::arg("opacities")=py::none(),
            py::arg("masks")=py::none(),py::arg("invert")=py::none(),py::arg("mode")="alpha",py::arg("smooth")=false,
            "GPU-composite TextureSource layers bottom-to-top as a transparent image; optional per-layer opacity, mask and inversion.")
        .def("captureReflection",&RenderTexture::captureReflection,py::arg("point"),py::arg("normal"),py::arg("draw"),
            py::arg("background")=Color{0,0,0},
            "Capture the active camera reflected across a world plane. Open scene callback controls clipping; use screen-aligned UV mapping.")
        .def("resize",&RenderTexture::resize,py::arg("width"),py::arg("height"));
    m.def("createRenderTarget",[](int width,int height){
        checkTextureThread();
        requireWindowView("createRenderTarget()");
        auto result=std::make_shared<RenderTexture>();
        result->resize(width,height);
        return result;
    },py::arg("width"),py::arg("height"));
}
