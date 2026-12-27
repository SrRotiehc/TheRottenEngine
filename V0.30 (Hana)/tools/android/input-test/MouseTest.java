package org.tre.input;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.Log;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;

public final class MouseTest extends Instrumentation {
    public void onCreate(Bundle args){super.onCreate(args);start();}
    private boolean event(UiAutomation ui,long start,int action,int tool,int source,int buttons,float x,float y) {
        MotionEvent.PointerProperties p=new MotionEvent.PointerProperties();
        p.id=0;p.toolType=tool;
        MotionEvent.PointerCoords c=new MotionEvent.PointerCoords();
        c.x=x;c.y=y;c.pressure=action==MotionEvent.ACTION_UP?0:1;c.size=1;
        MotionEvent ev=MotionEvent.obtain(start,SystemClock.uptimeMillis(),action,1,
            new MotionEvent.PointerProperties[]{p},new MotionEvent.PointerCoords[]{c},
            0,buttons,1,1,0,0,source,0);
        try{return ui.injectInputEvent(ev,true);}finally{ev.recycle();}
    }
    private boolean two(UiAutomation ui,long start,int action) {
        MotionEvent.PointerProperties[] properties={new MotionEvent.PointerProperties(),new MotionEvent.PointerProperties()};
        MotionEvent.PointerCoords[] coords={new MotionEvent.PointerCoords(),new MotionEvent.PointerCoords()};
        for(int k=0;k<2;k++){
            properties[k].id=k;properties[k].toolType=MotionEvent.TOOL_TYPE_FINGER;
            coords[k].x=220+100*k;coords[k].y=160+60*k;coords[k].pressure=1;coords[k].size=1;
        }
        MotionEvent ev=MotionEvent.obtain(start,SystemClock.uptimeMillis(),action,2,properties,coords,
            0,0,1,1,0,0,InputDevice.SOURCE_TOUCHSCREEN,0);
        try{return ui.injectInputEvent(ev,true);}finally{ev.recycle();}
    }
    private void key(UiAutomation ui,int code){
        long now=SystemClock.uptimeMillis();
        ui.injectInputEvent(new KeyEvent(now,now,KeyEvent.ACTION_DOWN,code,0),true);
        ui.injectInputEvent(new KeyEvent(now,SystemClock.uptimeMillis(),KeyEvent.ACTION_UP,code,0),true);
    }
    public void onStart(){
        Intent i=getTargetContext().getPackageManager().getLaunchIntentForPackage("org.tre.probe.project");
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        // The game now lives in a dedicated :tre process; startActivitySync
        // would reject a different-process Activity. UiAutomation injects
        // into the actual focused Android surface.
        getTargetContext().startActivity(i);
        SystemClock.sleep(12000);
        UiAutomation ui=getUiAutomation();
        key(ui,KeyEvent.KEYCODE_HOME);
        SystemClock.sleep(2200);
        getTargetContext().startActivity(i);
        // Forced-TCG emulator resume can take several seconds; do not send
        // the keyboard event while SDL is still discarding background input.
        SystemClock.sleep(7000);
        Log.i("TREInputTest","HOME_AND_RESUME_INJECTION");
        sendKeyDownUpSync(KeyEvent.KEYCODE_SPACE);
        SystemClock.sleep(1500);
        long start=SystemClock.uptimeMillis();
        boolean md=event(ui,start,MotionEvent.ACTION_DOWN,MotionEvent.TOOL_TYPE_MOUSE,InputDevice.SOURCE_MOUSE,MotionEvent.BUTTON_PRIMARY,140,150);
        SystemClock.sleep(800);
        boolean mu=event(ui,start,MotionEvent.ACTION_UP,MotionEvent.TOOL_TYPE_MOUSE,InputDevice.SOURCE_MOUSE,0,142,151);
        Log.i("TREInputTest","MOUSE_PRIMARY_INJECTION "+md+" "+mu);
        SystemClock.sleep(700);
        sendKeyDownUpSync(KeyEvent.KEYCODE_SPACE);
        SystemClock.sleep(1500);
        start=SystemClock.uptimeMillis();
        boolean td=event(ui,start,MotionEvent.ACTION_DOWN,MotionEvent.TOOL_TYPE_FINGER,InputDevice.SOURCE_TOUCHSCREEN,0,220,160);
        SystemClock.sleep(700);
        boolean second=two(ui,start,MotionEvent.ACTION_POINTER_DOWN|(1<<MotionEvent.ACTION_POINTER_INDEX_SHIFT));
        SystemClock.sleep(1100);
        boolean secondUp=two(ui,start,MotionEvent.ACTION_POINTER_UP|(1<<MotionEvent.ACTION_POINTER_INDEX_SHIFT));
        boolean tu=event(ui,start,MotionEvent.ACTION_UP,MotionEvent.TOOL_TYPE_FINGER,InputDevice.SOURCE_TOUCHSCREEN,0,220,160);
        Log.i("TREInputTest","MULTITOUCH_INJECTION "+td+" "+second+" "+secondUp+" "+tu);
        SystemClock.sleep(2500);
        finish(0,new Bundle());
    }
}
