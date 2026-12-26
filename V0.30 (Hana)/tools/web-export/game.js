import {loadPyodide} from "./runtime/pyodide.mjs";
const canvas=document.querySelector("#canvas"),status=document.querySelector("#status"),start=document.querySelector("#start");
let py,stopped=false,frames=0;
async function verified(path,expected){
    if(!expected || typeof expected.size!=="number" || typeof expected.sha256!=="string")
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
function terminate(error){
    if(stopped)return;
    stopped=true;
    if(py){try{py.runPython("_web_finish()")}catch(err){console.error(err)}}
    document.body.dataset.result=error?"fail":"stopped";
    status.textContent=error?String(error):"Game ended.";
}
function draw(){
    if(stopped)return;
    try{
        const active=py.runPython("_web_frame()");
        frames++;
        document.body.dataset.frames=String(frames);
        if(active===false){terminate();return}
        requestAnimationFrame(draw);
    }catch(err){terminate(err)}
}
start.addEventListener("click",async()=>{
    start.disabled=true;
    status.textContent="Loading local Python/WASM runtime…";
    try{
        const config=await (await fetch("./export.json")).json();
        if(config.format!=="TRE-web-export" || config.version!==1 || config.abi!=="pyemscripten_2026_0_wasm32")
            throw Error("Unsupported TRE web export");
        const [wheel,project,api]=await Promise.all(["tre-web.whl","project.tre","project_api.py"].map(name=>verified(name,config.files[name])));
        py=await loadPyodide({indexURL:"./runtime/"});
        py.canvas.setCanvas3D(canvas);
        py.unpackArchive(wheel,"whl",{extractDir:"/lib/python3.14/site-packages"});
        py.FS.writeFile("/tmp/web-project.tre",project);
        py.FS.writeFile("/tmp/web-project-api.py",api);
        // No user path is interpolated in executable text. The trusted TRE
        // archive helper validates all byte counts/digests before running entry.
        py.runPython(`
import os,sys,runpy
_web_api=runpy.run_path("/tmp/web-project-api.py")
_web_project=_web_api["openProject"]("/tmp/web-project.tre")
os.chdir(_web_project.root)
sys.path.insert(0,_web_project.root)
_web_namespace=None
def _web_finish():
    global _web_project
    try:
        if _web_namespace is not None and callable(_web_namespace.get("close")):
            _web_namespace["close"]()
    finally:
        try:
            import tre
            tre.quit()
        finally:
            os.chdir("/")
            if _web_project is not None:
                if _web_project.root in sys.path: sys.path.remove(_web_project.root)
                _web_project.close()
                _web_project=None
_web_namespace=runpy.run_path(_web_project.entry,run_name="__tre_web_game__")
_web_callback=_web_namespace.get("frame")
if not callable(_web_callback):
    raise RuntimeError("Web entry must define non-blocking frame()")
def _web_frame():
    result=_web_callback()
    return result is not False
`);
        canvas.focus();
        status.textContent="Running";
        document.body.dataset.result="running";
        requestAnimationFrame(draw);
    }catch(err){terminate(err)}
},{once:true});
