"""GPU spatial and bounded motion-assisted temporal image regression."""
import math, statistics, time, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as e

def fails(kind, fn, *a, **kw):
    try: fn(*a,**kw)
    except kind:return
    raise AssertionError(fn.__name__)

def image(w,h,fn):
    return e.createTexture(w,h,bytes(c for y in range(h) for x in range(w) for c in fn(x,y)),"rgba8")
def visible(texture):
    w,h=texture.size()
    e.windowColor((0,0,0))
    e.loadHud(texture,pos=(0,0),size=(w,h),smooth=False).render()
    sw,sh,rgba=e.captureFrame()
    data=[tuple(rgba[(y*sw+x)*4:(y*sw+x)*4+4]) for y in range(h) for x in range(w)]
    e.flip()
    return data

def close(a,b,tol=2):
    assert all(abs(x-y)<=tol for x,y in zip(a,b)),(a,b)

e.start(128,96,"TRE reconstruction regression")
try:
    e.setFPS(0)
    # Premultiply before reconstruction: even if the transparent texel holds
    # saturated blue, it must contribute no blue to the composited output.
    a=image(2,1,lambda x,y:(255,0,0,255) if x==0 else (0,0,255,0))
    out=e.upscaleTexture(a,8,4,"bilinear")
    assert out.size()==(8,4) and out.textureFormat()=="rgba8"
    row=visible(out)[:8]
    for got,red in zip(row,(255,255,223,159,96,32,0,0)):close(got,(red,0,0,255))
    adaptive=e.upscaleTexture(a,8,4,"adaptive",.5)
    assert all(px[2]<=1 and px[1]<=1 for px in visible(adaptive))
    # Constant colors remain constant even for high sharpening; output independent.
    constant=image(3,2,lambda x,y:(24,78,130,128))
    bigger=e.upscaleTexture(constant,12,8,"adaptive",1)
    constant.unload()
    for px in visible(bigger):close(px,(12,39,65,255))
    # Axis-aligned analytic edge, ground truth is an ideal 2x resolution step.
    source=image(4,4,lambda x,y:(255,255,255,255) if x>=2 else (0,0,0,255))
    linear=visible(e.upscaleTexture(source,32,32,"bilinear"))
    edge=visible(e.upscaleTexture(source,32,32,"adaptive",.25))
    reference = [255 if x>=16 else 0 for y in range(32) for x in range(32)]
    mae=lambda pixels: sum(abs(p[0]-r) for p,r in zip(pixels,reference))/len(reference)
    l,aerr=mae(linear),mae(edge)
    assert aerr<l*.8,(l,aerr)
    print("TRE_UPSCALE_EDGE_MAE",l,aerr)
    assert all(p[0]==p[1]==p[2] for p in edge)
    # Pair with known global translation, including image-space Y sign.
    def square(x0,y0):
        return image(16,10,lambda x,y:(255,90,0,255) if x0<=x<x0+2 and y0<=y<y0+2 else (0,0,0,255))
    previous,current=square(2,1),square(6,3)
    middle=e.interpolateFrames(previous,current,.5,(4,2))
    data=visible(middle)
    found={(i%16,i//16) for i,p in enumerate(data) if p[0]>240}
    assert found=={(4,2),(5,2),(4,3),(5,3)},found
    assert sum(p[0] for p in data)==4*255
    assert visible(e.interpolateFrames(previous,current,0,(4,2)))==visible(previous)
    assert visible(e.interpolateFrames(previous,current,1,(4,2)))==visible(current)
    # Cut ignores stale/unloaded previous; mismatched non-cut fails.
    differently=image(4,3,lambda x,y:(20,50,100,255))
    fails(ValueError,e.interpolateFrames,previous,differently)
    previous.unload()
    reset=e.interpolateFrames(previous,differently,cut=True)
    assert visible(reset)==visible(differently)
    current.unload()
    assert visible(middle)==data
    fails(ValueError,e.upscaleTexture,source,1,1)
    fails(ValueError,e.upscaleTexture,source,64,64,"nonsense")
    fails(ValueError,e.upscaleTexture,source,64,64,"adaptive",float("nan"))
    fails((ValueError,RuntimeError),e.upscaleTexture,source,100000,100000)
    fails(ValueError,e.interpolateFrames,differently,differently,1.1)
    fails(ValueError,e.interpolateFrames,differently,differently,.5,(float("nan"),0))
    bad=e.createTexture(1,1,b"\xff","r8")
    fails(ValueError,e.upscaleTexture,bad,2,2)
    # RenderTexture source can be captured again after reconstruction: no
    # aliasing/feedback, queued state remains usable.
    target=e.createRenderTarget(8,8)
    red=e.loadHud("square",(0,0),(8,8),color=(255,0,0))
    green=e.loadHud("square",(0,0),(8,8),color=(0,255,0))
    target.capture(lambda:red.render())
    snap=e.upscaleTexture(target,16,16,"adaptive")
    target.capture(lambda:green.render())
    assert visible(snap)[0][:3]==(255,0,0)
    assert visible(target)[0][:3]==(0,255,0)
    # Two independently moving regions and an immobile HUD. Compare actual
    # pixels to an analytic midpoint, including motion on both axes.
    def pair(dx,dy):
        def pixel(x,y):
            if 8+dx<=x<22+dx and 8+dy<=y<22+dy:return (255,0,0,255)
            if 61-dx<=x<75-dx and 15-dy<=y<29-dy:return (0,0,255,255)
            if y<4 and 37<=x<48:return (0,255,0,255)
            return (0,0,0,255)
        return image(84,40,pixel)
    first=pair(0,0)
    start=visible(first)
    for dx,dy in ((4,0),(0,4),(4,2),(10,0)):
        last=pair(dx,dy)
        expected=visible(pair(dx//2,dy//2))
        errors={}
        for mode in ("blend","guarded","flow"):
            actual=visible(e.interpolateFrames(first,last,mode=mode))
            errors[mode]=sum(abs(x-y) for p,q in zip(actual,expected) for x,y in zip(p,q))
        assert errors["flow"]<min(errors["blend"],errors["guarded"])*.55,errors
        assert all(actual[84*y+x]==(0,255,0,255) for y in range(4) for x in range(37,48))
        print("TRE_MOTION_ABS_ERROR",dx,dy,errors)
    assert visible(e.interpolateFrames(first,last,0,mode="flow"))==start
    finish=visible(last)
    assert visible(e.interpolateFrames(first,last,1,mode="flow"))==finish
    first.unload()
    assert visible(e.interpolateFrames(first,last,cut=True,mode="flow"))==finish
    assert visible(e.interpolateFrames(last,last,mode="flow"))==finish
    # Two disjoint moving targets and static overlay. Test actual RGBA output,
    # including a gap where neither real frame has foreground at the midpoint.
    def crossing(dx,dy):
        def pixel(x,y):
            if 8+dx<=x<28+dx and 8+dy<=y<28+dy:return (255,0,0,255)
            if 95-dx<=x<115-dx and 59-dy<=y<79-dy:return (0,0,255,255)
            if y<4 and 37<=x<48:return (0,255,0,255)
            return (0,0,0,255)
        return image(128,96,pixel)
    left=crossing(0,0)
    for dx,dy in ((24,0),(32,0),(24,4),(36,0)):
        right=crossing(dx,dy)
        ideal=visible(crossing(dx//2,dy//2))
        errors={}
        for mode in ("blend","flow","pyramid","cascade"):
            pixels=visible(e.interpolateFrames(left,right,mode=mode))
            errors[mode]=sum(abs(a-b) for p,q in zip(pixels,ideal) for a,b in zip(p,q))/(4*128*96)
            assert pixels[:128*4]==ideal[:128*4]
        assert max(errors["pyramid"],errors["cascade"])<errors["flow"]*.65,errors
        print("TRE_PYRAMID_MAE",dx,dy,errors)
    for t,exact in ((0,left),(1,right)):
        assert visible(e.interpolateFrames(left,right,t,mode="pyramid"))==visible(exact)
    assert visible(e.interpolateFrames(left,right,cut=True,mode="pyramid"))==visible(right)
    assert visible(e.interpolateFrames(a,a,mode="pyramid"))==visible(a)
    # Non-axis-aligned trajectory, unchanged HUD, subframes and endpoints.
    diagonal=crossing(40,16)
    for t in (.25,.5,.75):
        ideal=visible(crossing(int(40*t),int(16*t)))
        result=visible(e.interpolateFrames(left,diagonal,t,mode="cascade"))
        assert result[:128*4]==ideal[:128*4]
        error=sum(abs(a-b) for p,q in zip(result,ideal) for a,b in zip(p,q))/(4*128*96)
        print("TRE_CASCADE_MAE",t,error)
        assert error<7, error
    for t,exact in ((0,left),(1,right)):
        assert visible(e.interpolateFrames(left,right,t,mode="cascade"))==visible(exact)
    assert visible(e.interpolateFrames(left,right,cut=True,mode="cascade"))==visible(right)
    assert visible(e.interpolateFrames(a,a,mode="cascade"))==visible(a)
    # On a shallow ramp, past samples should influence a compatible frame.
    # A disoccluded solid and a transparent background reject stale RGB.
    def ramp(offset):
        return image(8,5,lambda x,y:(28*x+offset,28*x+offset,28*x+offset,255))
    prev,now=ramp(0),ramp(4)
    base=visible(e.upscaleTexture(now,24,15))
    assert visible(e.upscaleTexture(now,24,15,"temporal"))==base
    assert visible(e.upscaleTexture(now,24,15,"temporal",previous=prev,history=0))==base
    temp=visible(e.upscaleTexture(now,24,15,"temporal",previous=prev))
    assert any(1<=p[0]-q[0]<=4 for p,q in zip(base,temp))
    assert all(abs(p[0]-q[0])<=5 for p,q in zip(base,temp))
    # Alternate brightness about the true ramp. The bounds also cover
    # samples on the first/last source texel at odd input dimensions.
    ideal=visible(e.upscaleTexture(ramp(2),24,15))
    error=lambda pixels:sum(abs(p[0]-q[0]) for p,q in zip(pixels,ideal))/len(ideal)
    print("TRE_TEMPORAL_RAMP_MAE",error(base),error(temp))
    assert error(temp)<error(base)
    solid=image(8,5,lambda x,y:(210,20,30,255))
    assert visible(e.upscaleTexture(solid,24,15,"temporal",previous=now))==[(210,20,30,255)]*360
    assert all(px[2]==0 for px in visible(e.upscaleTexture(a,8,4,"temporal",previous=a)))
    fails(ValueError,e.upscaleTexture,now,24,15,"temporal",previous=a)
    fails(ValueError,e.upscaleTexture,now,24,15,"adaptive",previous=prev)
    fails(ValueError,e.upscaleTexture,now,24,15,"temporal",history=1.01)
    fails(ValueError,e.setUpscaling,"temporal",history=float("nan"))
    fails(ValueError,e.interpolateFrames,last,last,mode="unknown")
    # Real final-window presentation path: reduced resolution, then switch back.
    e.setResolution(64,48)
    e.setUpscaling("adaptive",.3)
    fullscreen=e.loadHud("square",(0,0),(64,48),color=(200,10,50))
    fullscreen.render()
    e.flip()
    e.setUpscaling()
    fullscreen.render()
    e.flip()
    e.setResolution()
    e.setUpscaling("adaptive")
    e.flip()  # same-resolution direct rendering remains normal
    e.setUpscaling()
    fails(ValueError,e.setUpscaling,"invalid")
    # Readback synchronizes GPU execution. Record timings, not marketing FPS.
    test=image(48,32,lambda x,y:(x*5,y*7,(x+y)*3,255))
    for mode in ("bilinear","adaptive"):
        elapsed=[]
        for _ in range(8):
            begin=time.perf_counter()
            pix=visible(e.upscaleTexture(test,96,64,mode))
            elapsed.append((time.perf_counter()-begin)*1000)
        print("TRE_UPSCALE_END_TO_END_MS",mode,round(statistics.median(elapsed[2:]),3))
    print("TRE_GPU_RECONSTRUCTION_OK")
finally:e.quit()
fails(RuntimeError,e.upscaleTexture,source,8,8)
# Shader/context lifecycle: reopen and run another actual draw.
e.start(64,48)
try:
    out=e.upscaleTexture(image(1,1,lambda x,y:(50,60,70,255)),4,4)
    assert visible(out)[0][:3]==(50,60,70)
finally:e.quit()
print("TRE_RECONSTRUCTION_LIFECYCLE_OK")
