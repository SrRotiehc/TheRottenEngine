#pragma once
// Keep up to four render targets. A queued draw or a retained Python handle
// keeps the color attachment alive and prevents overwriting its contents.
namespace outputPool {
struct Slot {
    RenderTarget target;
    std::shared_ptr<LiveFrame> frame;
    void release(){target.destroy();frame.reset();}
};
std::array<Slot,4> slots;
void clear(){for(auto& slot:slots)slot.release();}
std::shared_ptr<Canvas> acquire(int width,int height){
    auto result=std::make_shared<Canvas>();
    result->width=width;result->height=height;
    Slot* dst=nullptr;
    for(auto& s:slots){
        if(!s.frame) {if(!dst || dst->frame)dst=&s;continue;}
        if(!s.frame.unique())continue;
        if(s.target.width==width && s.target.height==height){dst=&s;break;}
        if(!dst || (dst->frame && s.frame->revision<dst->frame->revision))dst=&s;
    }
    // Detaching an FBO is safe: clients own the frame, never the FBO.
    if(!dst){dst=&slots.back();dst->release();}
    if(!dst->frame || dst->target.width!=width || dst->target.height!=height){
        dst->release();
        auto frame=std::make_shared<LiveFrame>();
        dst->target.resize(width,height,RenderTarget::BlurImage);
        frame->id=dst->target.color;dst->target.color=0;
        dst->frame=std::move(frame);
    }
    dst->target.bind();
    result->image=dst->frame;result->image->revision=++nextRevision;
    return result;
}
}
