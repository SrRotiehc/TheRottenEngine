package org.tre.probe;
import android.util.Log;
import org.libsdl.app.SDLActivity;
import java.io.*;
import java.util.zip.*;
import java.nio.charset.StandardCharsets;

public final class TreActivity extends SDLActivity {
    private String text(String asset) throws IOException {
        try(InputStream in=getAssets().open(asset);ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[1024];int n;
            while((n=in.read(b))!=-1){if(out.size()+n>4096)throw new IOException("Invalid asset metadata");out.write(b,0,n);}
            return new String(out.toByteArray(),StandardCharsets.UTF_8);
        }
    }
    private boolean has(String name)throws IOException{
        for(String file:getAssets().list(""))if(name.equals(file))return true;
        return false;
    }
    private File extract(String archive,String prefix,String digest)throws IOException{
        if(!digest.matches("[0-9a-f]{64}"))throw new IOException("Invalid asset id");
        File directory=new File(getFilesDir(),prefix+"-"+digest);
        File complete=new File(getFilesDir(),prefix+"-"+digest+".complete");
        if(complete.isFile())return directory;
        if(!directory.isDirectory()&&!directory.mkdirs())throw new IOException("Cannot create asset prefix.");
        String base=directory.getCanonicalPath()+File.separator;
        try(ZipInputStream input=new ZipInputStream(getAssets().open(archive))){
            ZipEntry item;byte[] buffer=new byte[65536];
            while((item=input.getNextEntry())!=null){
                File target=new File(directory,item.getName());
                if(!target.getCanonicalPath().startsWith(base))throw new IOException("Invalid asset path");
                if(item.isDirectory()){target.mkdirs();continue;}
                target.getParentFile().mkdirs();
                try(OutputStream output=new FileOutputStream(target)){
                    int n;while((n=input.read(buffer))!=-1)output.write(buffer,0,n);
                }
            }
        }
        if(!complete.createNewFile())throw new IOException("Cannot mark extraction complete.");
        return directory;
    }
    @Override protected String[] getLibraries(){return new String[]{"SDL2","main"};}
    // SDLMain asks for args on its native-game thread, not the UI thread.
    @Override protected String[] getArguments(){
        try{
            File python=extract("python.zip","python",text("python-id.txt").trim());
            String nativeDir=getApplicationInfo().nativeLibraryDir;
            if(!has("project-id.txt"))return new String[]{python.getAbsolutePath(),nativeDir};
            File project=extract("project.zip","project",text("project-id.txt").trim());
            File entry=new File(project,text("project-entry.txt"));
            if(!entry.isFile()||!entry.getCanonicalPath().startsWith(project.getCanonicalPath()+File.separator))
                throw new IOException("Invalid project entry.");
            File saves=new File(getFilesDir(),"saves");
            if(!saves.isDirectory()&&!saves.mkdirs())throw new IOException("Cannot create save directory.");
            return new String[]{python.getAbsolutePath(),nativeDir,
                project.getAbsolutePath(),entry.getAbsolutePath(),saves.getAbsolutePath()};
        }catch(IOException ex){Log.e("TREProbe","Asset extraction failed",ex);return new String[]{};}
    }
}
