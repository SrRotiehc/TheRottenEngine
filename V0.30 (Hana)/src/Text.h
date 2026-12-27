#pragma once
#include <ft2build.h>
#include FT_FREETYPE_H
#include "TextMesh.h"
#include <filesystem>
#include <fstream>

// FreeType faces reference the original font bytes for their entire lifetime.
// Each font caches the most recently used glyphs, independent of HUD tint.
class Font {
    struct Glyph {
        unsigned index;
        int left,top,advance,width,height;
        blue::Bytes alpha;
    };
    blue::Bytes bytes;
    FT_Library library=nullptr;
    FT_Face face=nullptr;
    std::unordered_map<unsigned,Glyph> glyphs;
    std::size_t cached=0;
    const Glyph& glyph(unsigned cp) {
        auto it=glyphs.find(cp);
        if (it!=glyphs.end()) return it->second;
        unsigned index=FT_Get_Char_Index(face,cp);
        if (FT_Load_Glyph(face,index,FT_LOAD_RENDER | FT_LOAD_NO_BITMAP))
            throw std::runtime_error("TRE could not rasterize this glyph. Check the font file.");
        auto g=face->glyph;
        auto& b=g->bitmap;
        if (b.width>8192 || b.rows>8192 || (b.width && b.pixel_mode!=FT_PIXEL_MODE_GRAY))
            throw std::runtime_error("TRE unsupported font bitmap. Use a scalable outline font.");
        Glyph entry{index,g->bitmap_left,g->bitmap_top,int(g->advance.x>>6),int(b.width),int(b.rows),{}};
        if (b.width) for (unsigned j=0;j<b.rows;++j) {
            auto row=b.buffer+std::ptrdiff_t(j)*b.pitch;
            entry.alpha.insert(entry.alpha.end(),row,row+b.width);
        }
        if (cached+entry.alpha.size()>8*1024*1024 || glyphs.size()>=4096) {
            glyphs.clear();
            cached=0;
        }
        cached+=entry.alpha.size();
        return glyphs.emplace(cp,std::move(entry)).first->second;
    }
public:
    const int size;
    Font(const std::string& path,int pixels):size(pixels) {
        if (pixels<1 || pixels>1024) throw py::value_error("TRE loadFont() size must be 1 to 1024 pixels.");
        if (path.empty() || path.find('\0')!=std::string::npos) throw py::value_error("TRE loadFont() needs a file path.");
        std::ifstream file(std::filesystem::u8path(path),std::ios::binary|std::ios::ate);
        auto len=file.tellg();
        if (len<=0 || len>64*1024*1024)
            throw std::runtime_error("TRE cannot read font (maximum 64 MiB). "+path);
        bytes.resize(std::size_t(len));
        if (!file.seekg(0).read(reinterpret_cast<char*>(bytes.data()),std::streamsize(bytes.size())))
            throw std::runtime_error("TRE failed to read the font. "+path);
        if (FT_Init_FreeType(&library)) throw std::runtime_error("TRE could not initialize FreeType.");
        if (FT_New_Memory_Face(library,bytes.data(),FT_Long(bytes.size()),0,&face) ||
            FT_Set_Pixel_Sizes(face,0,pixels)) {
            FT_Done_FreeType(library);
            throw std::runtime_error("TRE invalid font. Use a scalable TTF or OTF file. "+path);
        }
    }
    size_t memory()const{return bytes.size();}
    ~Font(){ FT_Done_Face(face); FT_Done_FreeType(library); }
    Font(const Font&)=delete;
    // One engine world unit per font em; depth is in the same units.
    blue::MeshData extrude(const std::string& text,double depth){
        if(!(std::isfinite(depth)&&depth>=1e-5&&depth<=10000.))
            throw py::value_error("TRE loadText3D(): depth must be finite and in [0.00001, 10000].");
        if(text.size()>16384)throw py::value_error("TRE loadText3D(): text exceeds 16384 UTF-8 bytes.");
        blue::textMesh::Builder builder(depth);
        const double inv=1./(64.*size);
        const double lineHeight=std::max(1.,face->size->metrics.height*inv);
        unsigned previous=0;
        for(size_t i=0;i<text.size();){
            unsigned cp=static_cast<unsigned char>(text[i++]);
            if(cp>=192){
                int n=cp<224?1:cp<240?2:3;
                cp&=(1u<<(6-n))-1;
                while(n--&&i<text.size())cp=cp*64+(text[i++]&63);
            }
            if(cp=='\r')continue;
            if(cp=='\n'){builder.offsetX=0;builder.offsetY-=lineHeight;previous=0;continue;}
            unsigned index=FT_Get_Char_Index(face,cp=='\t'?' ':cp);
            if(previous&&index&&FT_HAS_KERNING(face)){
                FT_Vector k{};
                FT_Get_Kerning(face,previous,index,FT_KERNING_UNFITTED,&k);
                builder.offsetX+=k.x*inv;
            }
            if(FT_Load_Glyph(face,index,FT_LOAD_NO_BITMAP|FT_LOAD_NO_HINTING)||
               face->glyph->format!=FT_GLYPH_FORMAT_OUTLINE)
                throw std::runtime_error("TRE loadText3D(): use a scalable outline font.");
            builder.glyph(face->glyph->outline,inv);
            builder.offsetX+=face->glyph->advance.x*inv*(cp=='\t'?4:1);
            previous=index;
        }
        return builder.finish();
    }
    blue::Image raster(const std::string& text) {
        // The Python str caster supplies valid UTF-8. Measure bearings and
        // descenders before painting so italic and accented glyphs fit.
        int height=std::max(1,int(face->size->metrics.height>>6));
        int baseline=int(face->size->metrics.ascender>>6);
        int left=0,top=0,right=1,bottom=height;
        int limit=int(std::min(16384u,textureLimit()));
        blue::Image result;
        for (int pass=0;pass<2;++pass) {
            int x=0,y=baseline;
            unsigned previous=0;
            for (std::size_t i=0;i<text.size();) {
                unsigned cp=static_cast<unsigned char>(text[i++]);
                if (cp>=192) {
                    int n=cp<224?1:cp<240?2:3;
                    cp&=(1u<<(6-n))-1;
                    while (n-- && i<text.size()) cp=cp*64+(text[i++]&63);
                }
                if (cp=='\r') continue;
                if (cp=='\n') {
                    x=0; y+=height; previous=0;
                    bottom=std::max(bottom,y-baseline+height);
                    if (bottom-top>limit) throw py::value_error("TRE text has too many lines.");
                    continue;
                }
                auto& g=glyph(cp=='\t'?' ':cp);
                if (previous && g.index && FT_HAS_KERNING(face)) {
                    FT_Vector k{};
                    FT_Get_Kerning(face,previous,g.index,FT_KERNING_DEFAULT,&k);
                    x+=int(k.x>>6);
                }
                int gx=x+g.left,gy=y-g.top;
                x+=g.advance*(cp=='\t'?4:1);
                previous=g.index;
                if (!pass) {
                    left=std::min(left,gx);
                    top=std::min(top,gy);
                    right=std::max({right,x,gx+g.width});
                    bottom=std::max(bottom,gy+g.height);
                    if (right-left>limit || bottom-top>limit)
                        throw py::value_error("TRE text exceeds the texture limit. Split it into shorter lines.");
                } else for (int j=0;j<g.height;++j) for (int k=0;k<g.width;++k) {
                    auto src=g.alpha[j*g.width+k];
                    auto& dst=result.rgba[4*((gy-top+j)*result.width+gx-left+k)+3];
                    dst=std::uint8_t(src+(dst*(255-src)+127)/255);
                }
            }
            if (!pass) {
                result.allocate(right-left,bottom-top,limit);
                std::fill(result.rgba.begin(),result.rgba.end(),255);
                for (std::size_t k=3;k<result.rgba.size();k+=4) result.rgba[k]=0;
            }
        }
        return result;
    }
};

struct Text:Canvas {
    std::shared_ptr<Font> font;
    std::string value;
    void set(std::shared_ptr<Font> next,std::string text) {
        check();
        if (!next) throw py::type_error("TRE text needs a font from loadFont().");
        if (font==next && value==text) return;
        publish(next->raster(text));
        value=std::move(text);
        font=std::move(next);
    }
};
resources::Cache<Font> fonts;
auto cachedFont(const std::string& path,int size){
    return fonts.get(path,size,[&]{return std::make_shared<Font>(path,size);},
        [](Font& font){return font.memory()+8*1024*1024;});
}
void clearResourceCache(){
    textureCache.clear();resources::spheres.clear();
    fonts.clear();resources::images.clear();resources::models.clear();resources::sounds.clear();
    resources::evictions=resources::hits=resources::misses=0;
}
void bindFonts(py::module_& m) {
    py::class_<Font>(m,"Font").def("size",[](Font& f){return f.size;});
    m.def("loadFont",[](const std::string& path,int size){
        return cachedFont(path,size);
    },py::arg("path"),py::arg("size")=24);
    py::class_<Text,Canvas>(m,"Text")
        .def("text",[](Text& t){return t.value;})
        .def("text",[](Text& t,const std::string& s){t.set(t.font,s);},py::arg("value"))
        .def("font",[](Text& t){return t.font;})
        .def("font",[](Text& t,std::shared_ptr<Font> f){t.set(f,t.value);},py::arg("font"));
    m.def("loadText",[](const std::string& text,std::shared_ptr<Font> font){
        requireGL();
        auto t=std::make_shared<Text>();
        t->set(font,text);
        return t;
    },py::arg("text"),py::arg("font"));
}
