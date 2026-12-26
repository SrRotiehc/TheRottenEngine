#pragma once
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
struct RenderTexture:Canvas {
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
    void publishView(bool transparent){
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
                gl.BlitFramebuffer(0,0,w_x,w_y,0,w_y,w_x,0,GL_COLOR_BUFFER_BIT,GL_NEAREST);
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
    void capture(py::handle draw,Color background,bool transparent){
        checkTextureThread();
        check();
        requireWindowView("RenderTexture.capture()");
        if(!PyCallable_Check(draw.ptr()))
            throw py::type_error("TRE RenderTexture.capture() expects a drawing callback.");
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
        g_camera=camera;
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
            py::borrow<py::object>(draw)();
            clearFrame();
            finishLayers();
            effects::finish();
            publishView(transparent);
            camera=g_camera;
        }catch(...){
            restore();
            throw;
        }
        restore();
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
void bindOffscreen(py::module_& m){
    py::class_<RenderTexture,Canvas>(m,"RenderTexture")
        .def("capture",&RenderTexture::capture,py::arg("draw"),py::arg("background")=Color{0,0,0},py::arg("transparent")=false)
        .def("resize",&RenderTexture::resize,py::arg("width"),py::arg("height"));
    m.def("createRenderTarget",[](int width,int height){
        checkTextureThread();
        requireWindowView("createRenderTarget()");
        auto result=std::make_shared<RenderTexture>();
        result->resize(width,height);
        return result;
    },py::arg("width"),py::arg("height"));
}
