package org.tre.probe;

import android.app.Activity;
import android.os.*;
import android.content.Intent;

// Runs outside :tre. Wait for the old VM to actually die before starting
// a new game. A second context loss in the same minute never loops.
public final class RecoveryActivity extends Activity {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if(state!=null){finish();return;}
        Bundle extras=getIntent().getExtras();
        if(extras==null || !extras.containsKey("game")){finish();return;}
        IBinder token=extras.getBinder("game");
        Handler handler=new Handler(Looper.getMainLooper());
        Runnable restart=()->{
            if(isFinishing() || isDestroyed())return;
            android.util.Log.i("TREProbe","Restarting private SDL process");
            startActivity(new Intent(this,TreActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            finish();
        };
        // Allow ActivityManager to finish retiring the previous process,
        // including when the binder was already dead during handoff.
        if(token==null)handler.postDelayed(restart,500);
        else try { token.linkToDeath(()->handler.postDelayed(restart,500),0); }
        catch(RemoteException dead){handler.postDelayed(restart,500);}
        handler.postDelayed(()->{if(!isFinishing())finish();},8000);
    }
}
