#pragma once
// Each camera owns its controls. A frame keeps an immutable copy of the
// selected program until the last scene draw, even if a game reloads it.
namespace effects {
struct Program;
struct Settings {
    float blur=0, distance=0, range=2, defocus=6;
    float brightness=0, exposure=0, contrast=1, saturation=1, gamma=1, vignette=0;
    int preset=0;
    float strength=1;
    std::array<float,3> params{};
    bool includeHud=false;
    std::shared_ptr<Program> custom;

    bool soften() const { return blur>0 || (distance>0 && defocus>0); }
    bool enabled() const {
        return soften() || brightness!=0 || exposure!=0 || contrast!=1 || saturation!=1 ||
               gamma!=1 || vignette!=0 || (strength>0 && (preset || custom));
    }
};
struct Frame {
    RenderTarget raw, horizontal;
    Settings settings;
    // renderScene() may expose a preview before more 3D submissions.
    // Once the first unfiltered overlay starts, the output is final.
    enum Stage { Direct, Capturing, Preview } stage=Direct;
    void destroy() {
        raw.destroy();
        horizontal.destroy();
        settings={};
        stage=Direct;
    }
};
inline Frame frame;
void begin();
void finish(bool overlay=false);
void shutdown();
} // namespace effects
