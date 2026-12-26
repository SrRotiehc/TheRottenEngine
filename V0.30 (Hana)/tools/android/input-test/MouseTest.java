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
    public void onStart(){
        Intent i=getTargetContext().getPackageManager().getLaunchIntentForPackage("org.tre.probe.project");
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        startActivitySync(i);
        SystemClock.sleep(12000);
        UiAutomation ui=getUiAutomation();
        sendKeyDownUpSync(KeyEvent.KEYCODE_SPACE);
        SystemClock.sleep(1200);
        long start=SystemClock.uptimeMillis();
        boolean md=event(ui,start,MotionEvent.ACTION_DOWN,MotionEvent.TOOL_TYPE_MOUSE,InputDevice.SOURCE_MOUSE,MotionEvent.BUTTON_PRIMARY,140,150);
        SystemClock.sleep(800);
        boolean mu=event(ui,start,MotionEvent.ACTION_UP,MotionEvent.TOOL_TYPE_MOUSE,InputDevice.SOURCE_MOUSE,0,142,151);
        Log.i("TREInputTest","MOUSE_PRIMARY_INJECTION "+md+" "+mu);
        SystemClock.sleep(2200);
        start=SystemClock.uptimeMillis();
        boolean td=event(ui,start,MotionEvent.ACTION_DOWN,MotionEvent.TOOL_TYPE_FINGER,InputDevice.SOURCE_TOUCHSCREEN,0,220,160);
        SystemClock.sleep(1100);
        boolean tu=event(ui,start,MotionEvent.ACTION_UP,MotionEvent.TOOL_TYPE_FINGER,InputDevice.SOURCE_TOUCHSCREEN,0,220,160);
        Log.i("TREInputTest","TOUCH_INJECTION "+td+" "+tu);
        SystemClock.sleep(2500);
        finish(0,new Bundle());
    }
}
