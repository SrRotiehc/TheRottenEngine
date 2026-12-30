const canvas=document.querySelector("#canvas"),status=document.querySelector("#status");
const storage=document.querySelector("#storage"),start=document.querySelector("#start"),stop=document.querySelector("#stop"),retrySave=document.querySelector("#retry-save");
let py,stopped=false,frames=0,raf=0,persistent=false,savePath="",syncInFlight=null,syncTimer=0;

async function verified(path,expected){
    if(!expected || !Number.isSafeInteger(expected.size) || expected.size<0 ||
       typeof expected.sha256!=="string" || !/^[a-f0-9]{64}$/.test(expected.sha256))
        throw Error("Incomplete export manifest");
    const res=await fetch(path);
    if(!res.ok)throw Error("Cannot fetch "+path);
    const bytes=new Uint8Array(await res.arrayBuffer());
    if(bytes.length!==expected.size)throw Error("Size mismatch: "+path);
    const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
    const hex=Array.from(digest,x=>x.toString(16).padStart(2,"0")).join("");
    if(hex!==expected.sha256)throw Error("SHA-256 mismatch: "+path);
    return bytes;
}
function syncFS(populate){
    return new Promise((resolve,reject)=>py.FS.syncfs(populate,err=>err?reject(err):resolve()));
}
async function setupSaves(config){
    const id=config.save_id ?? config.files["project.tre"].sha256;
    if(typeof id!=="string" || !/^[A-Za-z0-9_-]{1,64}$/.test(id))throw Error("Invalid save namespace");
    savePath="/tre-saves/"+id;
    py.FS.mkdirTree(savePath);
    let mounted=false;
    try{
        const fs=py.FS.filesystems.IDBFS;
        if(!fs || !globalThis.indexedDB)throw Error("IndexedDB is unavailable");
        py.FS.mount(fs,{},savePath);
        mounted=true;
        await syncFS(true);
        persistent=true;
        storage.textContent="Persistent saves enabled (browser storage).";
        document.body.dataset.storage="persistent";
    }catch(err){
        if(mounted){try{py.FS.unmount(savePath)}catch(unmountError){throw unmountError}}
        storage.textContent="Temporary saves only: "+String(err);
        document.body.dataset.storage="temporary";
    }
    py.globals.set("_tre_web_save_path",savePath);
    py.globals.set("_tre_web_save_persistent",persistent?"1":"0");
}
function flushSaves(){
    if(!persistent || !py)return Promise.resolve(false);
    if(syncInFlight)return syncInFlight;
    syncInFlight=syncFS(false).then(()=>{
        retrySave.hidden=true;
        storage.textContent="Browser saves synchronized.";
        document.body.dataset.storage="synchronized";
        return true;
    }).catch(err=>{
        retrySave.hidden=false;
        storage.textContent="Save synchronization failed: "+String(err);
        document.body.dataset.storage="error";
        return false;
    }).finally(()=>{syncInFlight=null});
    return syncInFlight;
}
async function terminate(error){
    if(stopped)return;
    stopped=true;
    stop.disabled=true;
    cancelAnimationFrame(raf);
    clearInterval(syncTimer);
    if(py){
        try{py.runPython("if '_web_finish' in globals(): _web_finish()")}
        catch(err){error??=err;console.error(err)}
    }
    if(syncInFlight)await syncInFlight;
    const saved=!persistent || await flushSaves();
    document.body.dataset.result=error?"fail":(saved?"stopped":"stopped-unsaved");
    status.textContent=error?String(error):(saved?"Game ended. Reload to play again.":"Game stopped, but persistent saves were not synchronized. Retry before reloading.");
}
let frameInterval=0,nextFrame=0;
function draw(timestamp){
    if(stopped)return;
    try{
        if(frameInterval>0 && timestamp+0.5<nextFrame){raf=requestAnimationFrame(draw);return}
        const active=py.runPython("_web_frame()");
        const interval=py.runPython("_web_interval()");
        if(interval!==frameInterval || nextFrame===0 || timestamp-nextFrame>interval){nextFrame=timestamp+interval}
        else{nextFrame+=interval}
        frameInterval=interval;
        frames++;
        document.body.dataset.frames=String(frames);
        if(active===false){void terminate();return}
        raf=requestAnimationFrame(draw);
    }catch(err){void terminate(err)}
}
stop.addEventListener("click",()=>void terminate());
retrySave.addEventListener("click",async()=>{
    if(await flushSaves() && stopped && document.body.dataset.result==="stopped-unsaved"){
        document.body.dataset.result="stopped";
        status.textContent="Game ended. Browser saves synchronized. Reload to play again.";
    }
});
canvas.addEventListener("pointerdown",()=>canvas.focus());
document.addEventListener("visibilitychange",()=>{
    if(document.visibilityState==="hidden")void flushSaves();
});
addEventListener("pagehide",()=>{if(!stopped)void flushSaves()});
start.addEventListener("click",async()=>{
    start.disabled=true;
    status.textContent="Loading local Python/WASM runtime…";
    try{
        if(!globalThis.crypto?.subtle)throw Error("Serve this export through HTTPS or localhost HTTP.");
        const response=await fetch("./export.json");
        if(!response.ok)throw Error("Cannot fetch export.json");
        const config=await response.json();
        if(config.format!=="TRE-web-export" || config.version!==1 || config.abi!=="pyemscripten_2026_0_wasm32")
            throw Error("Unsupported TRE web export");
        const [wheel,project,api]=await Promise.all(["tre-web.whl","project.tre","project_api.py"].map(name=>verified(name,config.files[name])));
        const {loadPyodide}=await import("./runtime/pyodide.mjs");
        py=await loadPyodide({indexURL:"./runtime/"});
        py.canvas.setCanvas3D(canvas);
        py.unpackArchive(wheel,"whl",{extractDir:"/lib/python3.14/site-packages"});
        py.FS.writeFile("/tmp/web-project.tre",project);
        py.FS.writeFile("/tmp/web-project-api.py",api);
        await setupSaves(config);
        // The official project helper validates every member before running.
        py.runPython(`
import os,sys,runpy
os.environ["TRE_WEB_SAVE_DIR"]=_tre_web_save_path
os.environ["TRE_WEB_SAVE_PERSISTENT"]=_tre_web_save_persistent
_web_project=None
_web_namespace=None
def _web_finish():
    global _web_project
    try:
        if _web_namespace is not None and callable(_web_namespace.get("close")):
            _web_namespace["close"]()
    finally:
        try:
            if "tre" in sys.modules:
                sys.modules["tre"].quit()
        finally:
            os.chdir("/")
            if _web_project is not None:
                if _web_project.root in sys.path: sys.path.remove(_web_project.root)
                _web_project.close()
                _web_project=None
_web_api=runpy.run_path("/tmp/web-project-api.py")
_web_project=_web_api["openProject"]("/tmp/web-project.tre")
os.chdir(_web_project.root)
sys.path.insert(0,_web_project.root)
_web_namespace=runpy.run_path(_web_project.entry,run_name="__tre_web_game__")
_web_callback=_web_namespace.get("frame")
if not callable(_web_callback):
    raise RuntimeError("Web entry must define non-blocking frame()")
def _web_interval():
    module=sys.modules.get("tre")
    return module._webFrameInterval() if module is not None else 0.0
def _web_frame():
    result=_web_callback()
    return result is not False
`);
        canvas.focus();
        status.textContent="Running";
        stop.disabled=false;
        document.body.dataset.result="running";
        if(persistent)syncTimer=setInterval(()=>void flushSaves(),2000);
        raf=requestAnimationFrame(draw);
    }catch(err){void terminate(err)}
},{once:true});
