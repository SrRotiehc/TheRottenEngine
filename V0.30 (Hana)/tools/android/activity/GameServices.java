package org.tre.probe;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Bitmap;
import android.os.*;
import android.provider.MediaStore;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.nio.charset.StandardCharsets;

final class GameServices {
    private final Activity app;
    static final int PHOTO=19741;
    private volatile String state="idle", insets="0 0 0 0 0 0";
    private VideoView player;
    private final android.os.Binder game=new Binder();
    GameServices(Activity app){this.app=app;}

    void observe(){
        View root=app.getWindow().getDecorView();
        root.getViewTreeObserver().addOnGlobalLayoutListener(()->update(root));
        root.post(()->update(root));
    }
    void refreshInsets(){
        View root=app.getWindow().getDecorView();
        root.post(()->update(root));
    }
    private void update(View root){
        WindowInsets w=root.getRootWindowInsets();
        if(w==null)return;
        int l=w.getSystemWindowInsetLeft(),t=w.getSystemWindowInsetTop();
        int r=w.getSystemWindowInsetRight(),b=w.getSystemWindowInsetBottom();
        if(Build.VERSION.SDK_INT>=28 && w.getDisplayCutout()!=null){
            DisplayCutout cut=w.getDisplayCutout();
            l=Math.max(l,cut.getSafeInsetLeft()); t=Math.max(t,cut.getSafeInsetTop());
            r=Math.max(r,cut.getSafeInsetRight()); b=Math.max(b,cut.getSafeInsetBottom());
        }
        View content=app.findViewById(android.R.id.content);
        if(content==null)return;
        int[] at=new int[2];content.getLocationInWindow(at);
        insets=content.getWidth()+" "+content.getHeight()+" "+Math.max(0,l-at[0])+" "+Math.max(0,t-at[1])+" "+
            Math.max(0,r-root.getWidth()+content.getWidth()+at[0])+" "+Math.max(0,b-root.getHeight()+content.getHeight()+at[1]);
    }
    void restart(){
        long now=SystemClock.elapsedRealtime();
        android.content.SharedPreferences prefs=app.getSharedPreferences("recovery",0);
        long last=prefs.getLong("last",-60001);
        if(now>=last && now-last<60000)return;
        if(!prefs.edit().putLong("last",now).commit())return;
        Bundle data=new Bundle();
        data.putBinder("game",game);
        app.startActivity(new Intent(app,RecoveryActivity.class).putExtras(data));
        app.finish();
    }
    private void closeVideo(String result){
        VideoView current=player;
        player=null;
        if(current!=null){
            current.stopPlayback();
            if(current.getParent() instanceof ViewGroup)((ViewGroup)current.getParent()).removeView(current);
        }
        state=result;
    }
    void dispose(){if(player!=null)closeVideo("stopped");}

    synchronized String request(String action,String path){
        if(action.equals("insets"))return insets;
        if(action.equals("status"))return state;
        if(action.equals("restart")){app.runOnUiThread(this::restart);return "requested";}
        if(action.equals("stop")){app.runOnUiThread(this::dispose);return "requested";}
        if(state.equals("busy") || state.equals("playing"))return "busy";
        state="busy";
        app.runOnUiThread(()->{
            try{
                if(action.equals("video")){
                    File movie=new File(path).getCanonicalFile();
                    if(!movie.isFile() || !movie.getPath().startsWith(app.getFilesDir().getCanonicalPath()+"/"))
                        throw new IOException("Video must be an app-private file");
                    VideoView view=new VideoView(app);
                    player=view;
                    view.setZOrderMediaOverlay(true);
                    app.addContentView(view,new FrameLayout.LayoutParams(-1,-1,Gravity.CENTER));
                    view.setOnCompletionListener(mp->{if(player==view)closeVideo("complete");});
                    view.setOnErrorListener((mp,what,extra)->{if(player==view)closeVideo("error: codec "+what);return true;});
                    view.setVideoPath(movie.getPath());
                    state="playing";
                    view.start();
                }else if(action.equals("photo")){
                    // The system camera owns consent and capture. No microphone,
                    // camera or public storage permission is needed by this app.
                    app.startActivityForResult(new Intent(MediaStore.ACTION_IMAGE_CAPTURE),PHOTO);
                }else state="error: unsupported request";
            }catch(Exception e){closeVideo("error: "+e.getMessage());}
        });
        return "requested";
    }
    void photoResult(int result,Intent data){
        if(result!=Activity.RESULT_OK || data==null || data.getExtras()==null){state="cancelled";return;}
        Object value=data.getExtras().get("data");
        if(!(value instanceof Bitmap)){state="error: no camera preview";return;}
        try{
            File dir=new File(app.getFilesDir(),"saves");
            if(!dir.isDirectory()&&!dir.mkdir())throw new IOException("Cannot create saves");
            File image=File.createTempFile("photo-",".jpg",dir);
            try(FileOutputStream out=new FileOutputStream(image)){
                if(!((Bitmap)value).compress(Bitmap.CompressFormat.JPEG,95,out))throw new IOException("Cannot encode preview");
            }
            state="photo:"+image.getAbsolutePath();
        }catch(Exception e){state="error: "+e.getMessage();}
    }
}
