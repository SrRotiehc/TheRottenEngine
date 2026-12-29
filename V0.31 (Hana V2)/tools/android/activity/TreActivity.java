package org.tre.probe;

import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.util.Log;
import org.libsdl.app.SDLActivity;
import java.io.*;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HashSet;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.zip.*;

public final class TreActivity extends SDLActivity {
    private final GameServices services=new GameServices(this);
    @Override public void onCreate(android.os.Bundle state){
        super.onCreate(state);
        services.observe();
    }
    @Override public void onConfigurationChanged(android.content.res.Configuration config){
        super.onConfigurationChanged(config);
        // The SDL surface and the embedded interpreter belong to this process.
        // Keep them alive while Android updates the display or system settings.
        services.refreshInsets();
        Log.i("TREProbe","TRE_ANDROID_CONFIG fontScale="+config.fontScale);
    }
    public byte[] treRequest(String action,byte[] value) {
        return services.request(action,new String(value,StandardCharsets.UTF_8)).getBytes(StandardCharsets.UTF_8);
    }
    @Override public void onActivityResult(int request,int result,android.content.Intent data){
        if(request==GameServices.PHOTO)services.photoResult(result,data);
        else super.onActivityResult(request,result,data);
    }
    private String text(String asset) throws IOException {
        try(InputStream in=getAssets().open(asset);ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[1024];int n;
            while((n=in.read(b))!=-1){if(out.size()+n>4096)throw new IOException("Invalid asset metadata");out.write(b,0,n);}
            return new String(out.toByteArray(),StandardCharsets.UTF_8);
        }
    }
    private boolean has(String name)throws IOException{
        String[] names=getAssets().list("");
        if(names!=null)for(String file:names)if(name.equals(file))return true;
        return false;
    }
    private static void mkdir(File directory)throws IOException{
        if(!directory.isDirectory()&&!directory.mkdirs())throw new IOException("Cannot create "+directory);
    }
    // Never recurse through a symlink, even if a previous trusted game
    // modified its writable cache. Os.lstat is available at minSdk 24.
    private static boolean realDirectory(File file)throws IOException{
        try{return OsConstants.S_ISDIR(Os.lstat(file.getAbsolutePath()).st_mode);}
        catch(ErrnoException ex){
            if(ex.errno==OsConstants.ENOENT)return false;
            throw new IOException("Cannot inspect "+file,ex);
        }
    }
    private static void remove(File file)throws IOException{
        try{
            if(OsConstants.S_ISDIR(Os.lstat(file.getAbsolutePath()).st_mode)){
                File[] children=file.listFiles();
                if(children==null)throw new IOException("Cannot list "+file);
                for(File child:children)remove(child);
            }
        }catch(ErrnoException ex){
            if(ex.errno==OsConstants.ENOENT)return;
            throw new IOException("Cannot inspect "+file,ex);
        }
        if(!file.delete())throw new IOException("Cannot remove "+file);
    }
    private void verifyArchive(String archive,String expected)throws IOException{
        try{
            MessageDigest digest=MessageDigest.getInstance("SHA-256");
            try(InputStream in=getAssets().open(archive)){
                byte[] buffer=new byte[65536];int n;
                while((n=in.read(buffer))!=-1)digest.update(buffer,0,n);
            }
            StringBuilder hex=new StringBuilder(64);
            for(byte b:digest.digest()){
                hex.append(Character.forDigit((b>>>4)&15,16));
                hex.append(Character.forDigit(b&15,16));
            }
            if(!hex.toString().equals(expected))throw new IOException("Bundled asset digest mismatch: "+archive);
        }catch(NoSuchAlgorithmException ex){throw new IOException("SHA-256 unavailable",ex);}
    }
    private File extract(String archive,String prefix,String digest)throws IOException{
        if(!digest.matches("[0-9a-f]{64}"))throw new IOException("Invalid asset id");
        File root=getFilesDir().getCanonicalFile();
        // v2 isolates any incomplete cache produced by the former direct
        // extraction implementation. Save files live in a different folder.
        File directory=new File(root,prefix+"-v2-"+digest);
        File complete=new File(root,prefix+"-v2-"+digest+".complete");
        try(RandomAccessFile lockFile=new RandomAccessFile(new File(root,".tre-extraction.lock"),"rw");
            FileLock ignored=lockFile.getChannel().lock()){
            // Reclaim only our own abandoned staging directories after a
            // prior process died mid-extraction. Never delete saves/caches
            // belonging to previous user projects.
            File[] children=root.listFiles();
            if(children==null)throw new IOException("Cannot list private asset root");
            for(File child:children){
                String name=child.getName();
                if(name.startsWith(".tre-stage-") && name.substring(11).matches(
                    "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"))remove(child);
            }
            if(complete.isFile()&&realDirectory(directory))return directory;
            remove(complete);
            remove(directory);
            verifyArchive(archive,digest);
            File stage=new File(root,".tre-stage-"+UUID.randomUUID());
            if(!stage.mkdir())throw new IOException("Cannot create staging directory");
            boolean published=false;
            try{
                String base=stage.getCanonicalPath()+File.separator;
                HashSet<String> names=new HashSet<>();
                long total=0;
                int count=0;
                try(ZipInputStream input=new ZipInputStream(getAssets().open(archive))){
                    ZipEntry item;byte[] buffer=new byte[65536];
                    while((item=input.getNextEntry())!=null){
                        String name=item.getName();
                        if(++count>50000||!names.add(name)||name.isEmpty()||name.startsWith("/")||
                           name.indexOf('\\')>=0||name.indexOf('\0')>=0)
                            throw new IOException("Invalid or duplicate bundled asset path");
                        File target=new File(stage,name);
                        if(!target.getCanonicalPath().startsWith(base))throw new IOException("Invalid asset path");
                        if(item.isDirectory()){mkdir(target);continue;}
                        mkdir(target.getParentFile());
                        if(!target.createNewFile())throw new IOException("Duplicate asset file");
                        long size=0;
                        try(FileOutputStream output=new FileOutputStream(target)){
                            int n;while((n=input.read(buffer))!=-1){
                                size+=n;total+=n;
                                if(size>256L*1024*1024||total>1024L*1024*1024)
                                    throw new IOException("Bundled asset extraction exceeds limits");
                                output.write(buffer,0,n);
                            }
                            output.getFD().sync();
                        }
                    }
                }
                // App-private lock guarantees only one extractor publishes.
                // Rename a completed sibling directory, never fill the live
                // directory progressively. A missing marker causes a rebuild.
                if(directory.exists())throw new IOException("Extraction target appeared unexpectedly");
                if(!stage.renameTo(directory))throw new IOException("Cannot atomically publish bundled assets");
                published=true;
                try(FileOutputStream marker=new FileOutputStream(complete)){
                    marker.write(digest.getBytes(StandardCharsets.US_ASCII));
                    marker.getFD().sync();
                }
                return directory;
            }finally{
                if(!published)remove(stage);
            }
        }
    }
    @Override protected String[] getLibraries(){return new String[]{"SDL2","main"};}
    // SDLMain asks for args on its native-game thread, not the UI thread.
    @Override protected String[] getArguments(){
        try{
            String nativeDir=getApplicationInfo().nativeLibraryDir;
            String abi=new File(nativeDir,"libtre_arm64.so").exists()?"arm64-v8a":"x86_64";
            String runtime="python-"+abi;
            File python=extract(runtime+".zip",runtime,text(runtime+"-id.txt").trim());
            String module=abi.equals("arm64-v8a")?"libtre_arm64.so":"libtre.so";
            if(new File(nativeDir,"libtre30.so").isFile()){
                android.app.ActivityManager am=(android.app.ActivityManager)getSystemService(ACTIVITY_SERVICE);
                if(am==null || am.getDeviceConfigurationInfo().reqGlEsVersion<0x30002) module="libtre30.so";
            }
            Log.i("TREProbe","TRE_ANDROID_SELECTED "+abi+" "+module);
            if(!has("project-id.txt"))return new String[]{python.getAbsolutePath(),nativeDir,module};
            File project=extract("project.zip","project",text("project-id.txt").trim());
            File entry=new File(project,text("project-entry.txt"));
            if(!entry.isFile()||!entry.getCanonicalPath().startsWith(project.getCanonicalPath()+File.separator))
                throw new IOException("Invalid project entry.");
            File saves=new File(getFilesDir(),"saves");
            mkdir(saves);
            return new String[]{python.getAbsolutePath(),nativeDir,module,
                project.getAbsolutePath(),entry.getAbsolutePath(),saves.getAbsolutePath()};
        }catch(IOException ex){Log.e("TREProbe","Asset extraction failed",ex);return new String[]{};}
    }
    @Override public void onDestroy(){
        Log.i("TREProbe","Activity stopping. Changing configuration="+isChangingConfigurations()
            +" finishing="+isFinishing()+" mask="+Integer.toHexString(getChangingConfigurations()));
        // Android can force recreation even after all advertised changes
        // have been handled (for example, a runtime resource overlay).
        // The SDL process exits below. Hand off before its Activity token
        // disappears, and never relaunch an explicitly closed game.
        if(isChangingConfigurations() && !isFinishing()){
            try { services.restart(); }
            catch(RuntimeException ex){Log.e("TREProbe","Recovery handoff failed",ex);}
        }
        services.dispose();
        // CPython/native bindings are process-global. Never start a second
        // interpreter in an old cached process. This Activity owns a dedicated
        // private :tre process; ordinary pause/resume does NOT destroy it.
        AtomicBoolean finished=new AtomicBoolean(false);
        Thread watchdog=new Thread(()->{
            try{Thread.sleep(3000);}catch(InterruptedException ignored){return;}
            if(!finished.get()){
                Log.w("TREProbe","Game did not exit during Activity shutdown; ending its private runtime process.");
                android.os.Process.killProcess(android.os.Process.myPid());
            }
        },"TRE-shutdown-watchdog");
        watchdog.setDaemon(true);
        watchdog.start();
        try{super.onDestroy();}
        finally{
            finished.set(true);
            watchdog.interrupt();
            android.os.Process.killProcess(android.os.Process.myPid());
        }
    }
}
