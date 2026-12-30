#pragma once
// A contiguous run preserves submission order. Use only one material per
// instance so a multi-part model never reorders overlapping surfaces.
struct Instance {
    ClipMatrix clip;
    float rows[3][4],normal[3][3],rgb[4];
};
std::vector<Instance> instanceData;
constexpr std::size_t batchLimit=4096;

void attribute(GLuint location,GLint count,GLsizei stride,std::size_t offset) {
    gl.EnableVertexAttribArray(location);
    gl.VertexAttribPointer(location,count,GL_FLOAT,GL_FALSE,stride,
                           reinterpret_cast<const void*>(offset));
    gl.VertexAttribDivisor(location,1);
}
void uploadInstances(Mesh& mesh,GLuint buffer=0) {
    gl.BindVertexArray(mesh.vao);
    gl.BindBuffer(GL_ARRAY_BUFFER,buffer?buffer:modelStream);
    if(!buffer)gl.BufferData(GL_ARRAY_BUFFER,GLsizeiptr(instanceData.size()*sizeof(Instance)),
                  instanceData.data(),GL_STREAM_DRAW);
    if (!mesh.instanced || buffer) {
        for (unsigned i=0;i<4;++i)
            attribute(5+i,4,sizeof(Instance),offsetof(Instance,clip)+i*4*sizeof(float));
        for (unsigned i=0;i<3;++i) {
            attribute(9+i,4,sizeof(Instance),offsetof(Instance,rows)+i*4*sizeof(float));
            attribute(12+i,3,sizeof(Instance),offsetof(Instance,normal)+i*3*sizeof(float));
        }
        attribute(15,4,sizeof(Instance),offsetof(Instance,rgb));
        mesh.instanced=!buffer;
    }
    gl.BindBuffer(GL_ARRAY_BUFFER,0);
}
bool compatible(const Model_set& a,const Model_set& b,bool light) {
    if(a.surface!=b.surface || a.irradiance!=b.irradiance)return false;
    if(a.overrideDiffuse!=b.overrideDiffuse || a.overrideNormal!=b.overrideNormal ||
       a.specular!=b.specular || a.shininess!=b.shininess || a.emission!=b.emission)return false;
    if(a.uv!=b.uv || a.cutoff!=b.cutoff || a.additive!=b.additive || a.blend!=b.blend ||
       a.shadowQuality!=b.shadowQuality)return false;
    if (a.mesh!=b.mesh || a.transparent!=b.transparent || a.skin!=b.skin || b.material->batches.size()!=1) return false;
    if (!light && (a.lit!=b.lit || a.receiveShadow!=b.receiveShadow)) return false;
    const auto& x=a.material->batches.front();
    const auto& y=b.material->batches.front();
    return x.texture==y.texture && x.normalMap==y.normalMap && x.color[3]==y.color[3];
}
// Animated skins use texture unit 5 for the current palette. Rigid
// instance runs reuse it for the previous clip matrix of each draw, so
// locations 0..15 and the ordinary instance stream stay unchanged.
struct InstanceHistory {
    std::vector<ClipMatrix> clips;
    GLuint texture=0,buffer=0;
    void append(const Submission& item){
        auto& history=stella::options;
        auto key=item.model.motionId;
        auto& clip=clips.emplace_back(ClipMatrix{});
        if(!key)return;
        history.now[key]=item.cameraClip;
        auto previous=history.before.find(key);
        if(previous!=history.before.end()){
            clip=previous->second;
            ++stats.motionObjects;
        }
    }
    void bind(){
#if !defined(TRE_GLES_BACKEND) && !defined(TRE_WEB_EXPERIMENT)
        if(!buffer){
            gl.GenBuffers(1,&buffer);
            glGenTextures(1,&texture);
        }
        gl.BindBuffer(GL_TEXTURE_BUFFER,buffer);
        gl.BufferData(GL_TEXTURE_BUFFER,GLsizeiptr(clips.size()*sizeof(ClipMatrix)),clips.data(),GL_STREAM_DRAW);
        gl.BindBuffer(GL_TEXTURE_BUFFER,0);
        gl.ActiveTexture(GL_TEXTURE5);
        glBindTexture(GL_TEXTURE_BUFFER,texture);
        gl.TexBuffer(GL_TEXTURE_BUFFER,GL_RGBA32F,buffer);
        gl.ActiveTexture(GL_TEXTURE0);
#endif
    }
    void destroy(){
        if(texture)releaseTextures(1,&texture);
        if(buffer)gl.DeleteBuffers(1,&buffer);
        *this={};
    }
} previousInstances;
void queueInstance(const Submission& item,bool light) {
    const auto& m=item.model;
    const auto& batch=m.material->batches.front();
    if(!light && stella::advanced() && !m.skin && !m.transparent && sceneTarget.motion &&
       effects::frame.stage!=effects::Frame::Capturing)previousInstances.append(item);
    auto& dst=instanceData.emplace_back();
    dst.rgb[3]=m.opacity;
    dst.clip=light?item.lightClip:item.cameraClip;
    for (int i=0;i<3;++i) {
        for (int j=0;j<4;++j) dst.rows[i][j]=item.transform[4*j+i];
        for (int j=0;j<3;++j) dst.normal[i][j]=item.normal[4*i+j];
        dst.rgb[i]=float(item.shade[i]*batch.color[i]*m.color[i]/255);
    }
}
