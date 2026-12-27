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
        IBinder token=getIntent().getExtras().getBinder("game");
        if(token==null){finish();return;}
        Handler handler=new Handler(Looper.getMainLooper());
        Runnable restart=()->{
            if(isFinishing())return;
            startActivity(new Intent(this,TreActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            finish();
        };
        try { token.linkToDeath(()->handler.post(restart),0); }
        catch(RemoteException dead){handler.post(restart);}
        handler.postDelayed(()->{if(!isFinishing())finish();},8000);
    }
}
