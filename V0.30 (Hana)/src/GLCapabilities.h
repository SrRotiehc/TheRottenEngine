#pragma once
// Read once per actual context, never infer capabilities from GPU names or
// the requested SDL attributes (drivers can return a different context).
struct GLCapabilities {
    int major=0,minor=0,profile=0;
    int textureSize=0,textureBufferSize=0,textureUnits=0,vertexTextureUnits=0;
    int combinedTextureUnits=0,attributes=0,drawBuffers=0,colorAttachments=0,timerBits=0,occlusionBits=0;
    std::array<GLint,2> viewport{};
    std::string vendor,renderer,version,glsl;
    std::vector<int> compressedFormats;
    bool bc123=false,bc45=false,bc67=false,etc2=false,astcLdr=false;

    static std::string string(GLenum name) {
        auto value=glGetString(name);
        return value?reinterpret_cast<const char*>(value):"";
    }
    static GLint integer(GLenum name) {
        GLint value=0;
        glGetIntegerv(name,&value);
        return value;
    }
    bool atLeast(int a,int b) const { return major>a || (major==a && minor>=b); }
    static bool extension(const char* name) { return SDL_GL_ExtensionSupported(name)==SDL_TRUE; }

    void read() {
        version=string(GL_VERSION);
#ifdef TRE_WEB_EXPERIMENT
        major=integer(GL_MAJOR_VERSION);
        minor=integer(GL_MINOR_VERSION);
        if(!atLeast(3,0))
            throw std::runtime_error("TRE WebGL experiment requires OpenGL ES 3.0 / WebGL2.");
#elif defined(TRE_GLES_BACKEND)
        if(version.rfind("OpenGL ES ",0)!=0)
            throw std::runtime_error("TRE experimental GLES backend requires OpenGL ES; got '"+version+"'.");
        major=integer(GL_MAJOR_VERSION);minor=integer(GL_MINOR_VERSION);
#ifdef TRE_EXPERIMENTAL_GLES30
        if(!atLeast(3,0))
            throw std::runtime_error("TRE experimental GLES30 backend requires OpenGL ES 3.0; got '"+version+"'.");
#else
        if(!atLeast(3,2))
            throw std::runtime_error("TRE experimental GLES backend requires OpenGL ES 3.2; got '"+version+"'.");
#endif
#else
        // GL_MAJOR_VERSION is only valid in GL >= 3; never issue that query
        // against an old or ES context, even if it returned bogus pointers.
        if (version.empty() || version[0]<'0' || version[0]>'9' ||
            version.find('.')==std::string::npos || std::stoi(version)<3)
            throw std::runtime_error("TRE start() requires desktop OpenGL 3.3 core; got '"+version+
                "'. Install a compatible graphics driver or select another GPU before start().");
        major=integer(GL_MAJOR_VERSION);
        minor=integer(GL_MINOR_VERSION);
        if (atLeast(3,2)) profile=integer(GL_CONTEXT_PROFILE_MASK);
        if (!atLeast(3,3) || !(profile&GL_CONTEXT_CORE_PROFILE_BIT))
            throw std::runtime_error("TRE start() requires desktop OpenGL 3.3 core; got '"+version+
                "' (profile "+std::to_string(profile)+"). Install a compatible graphics driver or select another GPU before start().");
#endif
        vendor=string(GL_VENDOR);
        renderer=string(GL_RENDERER);
        glsl=string(GL_SHADING_LANGUAGE_VERSION);
        textureSize=integer(GL_MAX_TEXTURE_SIZE);
#if defined(TRE_WEB_EXPERIMENT) || defined(TRE_EXPERIMENTAL_GLES30)
        textureBufferSize=0;
#else
        textureBufferSize=integer(GL_MAX_TEXTURE_BUFFER_SIZE);
#endif
        textureUnits=integer(GL_MAX_TEXTURE_IMAGE_UNITS);
        vertexTextureUnits=integer(GL_MAX_VERTEX_TEXTURE_IMAGE_UNITS);
        combinedTextureUnits=integer(GL_MAX_COMBINED_TEXTURE_IMAGE_UNITS);
        attributes=integer(GL_MAX_VERTEX_ATTRIBS);
        drawBuffers=integer(GL_MAX_DRAW_BUFFERS);
        colorAttachments=integer(GL_MAX_COLOR_ATTACHMENTS);
        glGetIntegerv(GL_MAX_VIEWPORT_DIMS,viewport.data());
        // The shaders reserve attribute locations 0..15, use five fragment
        // texture units, one vertex texture buffer and up to two MRTs.
        if (attributes<16 || textureUnits<5 || vertexTextureUnits<1 || combinedTextureUnits<6 ||
            textureSize<1024 ||
#if !defined(TRE_WEB_EXPERIMENT) && !defined(TRE_EXPERIMENTAL_GLES30)
            textureBufferSize<6 ||
#endif
            colorAttachments<2 || drawBuffers<2)
            throw std::runtime_error("TRE start() OpenGL driver reports insufficient rendering limits "
                "(vertex attributes, textures or draw buffers). Update the driver or select another GPU.");
#ifdef TRE_WEB_EXPERIMENT
        timerBits=occlusionBits=0;
#elif defined(TRE_GLES_BACKEND)
        // ES core occlusion; optional disjoint timing isn't enabled.
        timerBits=0;occlusionBits=1;
#else
        GLint bits=0;
        gl.GetQueryiv(GL_TIME_ELAPSED,GL_QUERY_COUNTER_BITS,&bits);
        timerBits=gl.GetQueryObjectui64v?std::max(bits,0):0;
        bits=0;
        gl.GetQueryiv(GL_ANY_SAMPLES_PASSED,GL_QUERY_COUNTER_BITS,&bits);
        occlusionBits=std::max(bits,0);
#endif
        // Advertised driver support is not a claim that TRE decodes an
        // arbitrary compressed file format. Include raw enumeration too.
#if defined(TRE_GLES_BACKEND)
        bc123=extension("GL_EXT_texture_compression_s3tc");
        bc45=extension("GL_EXT_texture_compression_rgtc");
        bc67=extension("GL_EXT_texture_compression_bptc");
        etc2=true;
        astcLdr=extension("GL_KHR_texture_compression_astc_ldr");
#elif !defined(TRE_WEB_EXPERIMENT)
        bc123=extension("GL_EXT_texture_compression_s3tc");
        bc45=atLeast(3,0) || extension("GL_ARB_texture_compression_rgtc");
        bc67=atLeast(4,2) || extension("GL_ARB_texture_compression_bptc");
        etc2=atLeast(4,3) || extension("GL_ARB_ES3_compatibility");
        astcLdr=extension("GL_KHR_texture_compression_astc_ldr");
#endif
        auto count=integer(GL_NUM_COMPRESSED_TEXTURE_FORMATS);
        if (count>0) {
            std::vector<GLint> formats(static_cast<std::size_t>(count));
            glGetIntegerv(GL_COMPRESSED_TEXTURE_FORMATS,formats.data());
            compressedFormats.assign(formats.begin(),formats.end());
        }
#ifdef TRE_WEB_EXPERIMENT
        // ES 3.0 version does not imply desktop BC/RGTC/BPTC formats.
        // Report actual enumerated formats, never infer unsupported families.
        auto has=[&](int format){return std::find(compressedFormats.begin(),compressedFormats.end(),format)!=compressedFormats.end();};
        bc123=has(0x83f1)&&has(0x83f2)&&has(0x83f3);
        bc45=has(0x8dbb)&&has(0x8dbd);
        bc67=has(0x8e8f)&&has(0x8e8c);
        etc2=has(0x9274)&&has(0x9278);
        astcLdr=has(0x93b0);
#endif
    }
    py::dict report() const {
        py::dict result,limits,compression;
        result["version"]=py::make_tuple(major,minor);
        result["version_string"]=version;
#ifdef TRE_WEB_EXPERIMENT
        result["profile"]="webgl2";
#elif defined(TRE_GLES_BACKEND)
        result["profile"]="es";
#else
        result["profile"]="core";
#endif
        result["vendor"]=vendor;
        result["renderer"]=renderer;
        result["glsl"]=glsl;
        limits["max_texture_size"]=textureSize;
        limits["max_texture_buffer_texels"]=textureBufferSize;
        limits["max_fragment_texture_units"]=textureUnits;
        limits["max_vertex_texture_units"]=vertexTextureUnits;
        limits["max_combined_texture_units"]=combinedTextureUnits;
        limits["max_vertex_attributes"]=attributes;
        limits["max_draw_buffers"]=drawBuffers;
        limits["max_color_attachments"]=colorAttachments;
        limits["max_viewport"]=py::make_tuple(viewport[0],viewport[1]);
        result["limits"]=limits;
        result["gpu_timer_bits"]=timerBits;
        result["occlusion_query_bits"]=occlusionBits;
        compression["bc1_bc2_bc3"]=bc123;
        compression["bc4_bc5"]=bc45;
        compression["bc6h_bc7"]=bc67;
        compression["etc2_eac"]=etc2;
        compression["astc_ldr"]=astcLdr;
        compression["enumerated_gl_formats"]=compressedFormats;
        result["compression"]=compression;
        return result;
    }
};
GLCapabilities glCaps;
