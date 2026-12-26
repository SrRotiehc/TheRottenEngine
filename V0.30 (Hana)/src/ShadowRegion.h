#pragma once
#include <algorithm>
#include <array>
#include <cmath>

namespace blue {
// Half-open pixel bounds in the orthographic light target. The same
// conservative projection drives culling, clearing and caster selection.
struct ShadowRegion {
    int left=0,bottom=0,right=0,top=0;
    int width() const { return right-left; }
    int height() const { return top-bottom; }
    int area() const { return width()*height(); }
    bool overlaps(ShadowRegion b) const {
        return left<b.right && right>b.left && bottom<b.top && top>b.bottom;
    }
    ShadowRegion intersect(ShadowRegion b) const {
        if (!overlaps(b)) return {};
        return {std::max(left,b.left),std::max(bottom,b.bottom),
                std::min(right,b.right),std::min(top,b.top)};
    }
    ShadowRegion shifted(int x,int y) const {
        return {left+x,bottom+y,right+x,top+y};
    }
    void include(ShadowRegion b) {
        if (!area()) { *this=b; return; }
        left=std::min(left,b.left);
        bottom=std::min(bottom,b.bottom);
        right=std::max(right,b.right);
        top=std::max(top,b.top);
    }
    static ShadowRegion project(const double* center,const double* radius,int size) {
        // Clamp before conversion. Keep a guard at rasterization boundaries.
        auto edge=[size](double value) {
            return (.5+.5*std::clamp(value,-1.,1.))*size;
        };
        for (int i=0;i<2;++i)
            if (!std::isfinite(center[i]) || !std::isfinite(radius[i])) return {0,0,size,size};
        return {std::max(0,int(std::floor(edge(center[0]-radius[0])))-2),
                std::max(0,int(std::floor(edge(center[1]-radius[1])))-2),
                std::min(size,int(std::ceil(edge(center[0]+radius[0])))+2),
                std::min(size,int(std::ceil(edge(center[1]+radius[1])))+2)};
    }
};

// Keep the previous and current footprints separate until both have been
// clipped to the retained texels. Old coverage restores any revealed surfaces.
struct ShadowDamage {
    ShadowRegion before,after;
};
template<class List>
ShadowDamage shadowDamage(const List& last,const List& current,int dx,int dy) {
    ShadowDamage result;
    std::size_t a=last.size(), b=current.size();
    if (a==b) {
        for (std::size_t i=0;i<a;++i) {
            if (last[i]==current[i]) continue;
            result.before.include(last[i].region.shifted(-dx,-dy));
            result.after.include(current[i].region);
        }
    } else {
        std::size_t i=0;
        while (i<a && i<b && last[i]==current[i]) ++i;
        while (i<a && i<b && last[a-1]==current[b-1]) { --a; --b; }
        for (auto k=i;k<a;++k) result.before.include(last[k].region.shifted(-dx,-dy));
        for (auto k=i;k<b;++k) result.after.include(current[k].region);
    }
    return result;
}

// XY are integer light texels (doubles to support large worlds). Z is the
// world-space depth origin. A depth change invalidates all depth comparisons.
struct ShadowWindow {
    double x=0,y=0,z=0;
    int offsetX=0,offsetY=0;
};

// The texture is a ring in both axes. Keep overlap in place and draw at
// most two exposed strips plus two disjoint patches inside the overlap.
struct ShadowUpdate {
    std::array<ShadowRegion,4> regions{};
    int count=0,pixels=0;
    void add(ShadowRegion r) {
        if (r.area()) { regions[count++]=r; pixels+=r.area(); }
    }
    void addDamage(ShadowRegion kept,ShadowDamage damage) {
        auto a=kept.intersect(damage.before);
        auto b=kept.intersect(damage.after);
        if (!a.area()) { add(b); return; }
        if (!b.area()) { add(a); return; }
        auto combined=a;
        combined.include(b);
        // Keep ordinary motion in one draw. For jumps and loop resets, avoid
        // rasterizing unrelated geometry in the gap between the two poses.
        if (!a.overlaps(b) && combined.area()>2*(a.area()+b.area())) {
            add(a);
            add(b);
        } else add(combined);
    }
    template<class List>
    ShadowUpdate(int size,bool valid,const ShadowWindow& old,ShadowWindow& next,
                 const List& last,const List& current) {
        const ShadowRegion full{0,0,size,size};
        double x=next.x-old.x, y=next.y-old.y;
        if (valid && next.z==old.z && std::abs(x)<size && std::abs(y)<size) {
            int dx=int(x),dy=int(y);
            auto kept=full.intersect(full.shifted(-dx,-dy));
            if (dx>0) add({kept.right,0,size,size});
            if (dx<0) add({0,0,kept.left,size});
            if (dy>0) add({kept.left,kept.top,kept.right,size});
            if (dy<0) add({kept.left,0,kept.right,kept.bottom});
            addDamage(kept,shadowDamage(last,current,dx,dy));
            if (pixels<full.area()*3/4) {
                next.offsetX=(old.offsetX+dx+size)%size;
                next.offsetY=(old.offsetY+dy+size)%size;
                return;
            }
        }
        next.offsetX=next.offsetY=0;
        count=pixels=0;
        add(full);
    }

    // Split virtual regions at texture seams. The viewport moves the whole
    // projection by integer pixels so clipping and culling stay in map space.
    template<class Draw>
    void visit(int size,const ShadowWindow& window,Draw draw) const {
        for (int i=0;i<count;++i) {
            for (int y=window.offsetY;y>-size;y-=size)
            for (int x=window.offsetX;x>-size;x-=size) {
                auto r=regions[i].intersect({-x,-y,size-x,size-y});
                if (r.area()) draw(r,x,y);
            }
        }
    }
};
} // namespace blue
