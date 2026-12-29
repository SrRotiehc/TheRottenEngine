#include <Python.h>
#include <android/log.h>
#include <SDL2/SDL.h>
#include <SDL2/SDL_main.h>
#define LOG(tag,...) __android_log_print(ANDROID_LOG_INFO,tag,__VA_ARGS__)
static PyObject* report(PyObject* self,PyObject* args){
    const char* msg=NULL;
    if(!PyArg_ParseTuple(args,"s",&msg))return NULL;
    LOG("TREProbe","%s",msg);
    Py_RETURN_NONE;
}
static PyMethodDef report_def={"report",report,METH_VARARGS,NULL};
__attribute__((visibility("default"))) int SDL_main(int argc,char** argv){
    if(argc!=4 && argc!=7){LOG("TREProbe","Bad args %d",argc);return 2;}
    PyConfig config;PyConfig_InitIsolatedConfig(&config);
    config.write_bytecode=0;
    config.install_signal_handlers=0;
    PyStatus st=PyConfig_SetBytesString(&config,&config.home,argv[1]);
    if(!PyStatus_Exception(st))st=PyConfig_SetBytesString(&config,&config.program_name,argv[0]);
    if(!PyStatus_Exception(st))st=Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if(PyStatus_Exception(st)){LOG("TREProbe","Python init error: %s",st.err_msg?st.err_msg:"unknown");return 3;}
    PyObject* global=PyModule_GetDict(PyImport_AddModule("__main__"));
    PyObject* path=PyUnicode_FromString(argv[2]);PyDict_SetItemString(global,"native_dir",path);Py_DECREF(path);
    PyObject* fn=PyCFunction_New(&report_def,NULL);
    PyDict_SetItemString(global,"report",fn);Py_DECREF(fn);
    PyObject* engineName=PyUnicode_FromString(argv[3]);
    PyDict_SetItemString(global,"engine_file",engineName);Py_DECREF(engineName);
    if(argc==7){
        const char* names[]={"project_dir","project_entry","save_dir"};
        for(int k=0;k<3;++k){
            PyObject* value=PyUnicode_FromString(argv[4+k]);
            PyDict_SetItemString(global,names[k],value);Py_DECREF(value);
        }
    }
    const char* setup=
    "import importlib.util, os, sys, time\n"
    "spec=importlib.util.spec_from_file_location('tre',os.path.join(native_dir,engine_file))\n"
    "tre=importlib.util.module_from_spec(spec)\n"
    "sys.modules['tre']=tre\n"
    "spec.loader.exec_module(tre)\n"
    "report('TRE_ANDROID_ACTIVITY_IMPORT_OK')\n";
    const char* proof=
    "tre.setCompatibility('auto')\n"
    "tre.setFPS(30)\n"
    "tre.start(128,96,'TRE Android GLES30 proof')\n"
    "report('TRE_ANDROID_GL_CONTEXT_OK '+str(tre.gpuName()))\n"
    "tre.setDynamicResolution(False)\n"
    "report('TRE_ANDROID_SAFE '+repr(tre.safeArea()))\n"
    "tre.setResolution(128,96)\n"
    "tre.setLighting(False)\n"
    "tre.windowColor((0,0,0))\n"
    "cube=tre.loadModel('cube',color=(255,0,0),lit=False)\n"
    "hud=tre.loadHud('square',pos=(0,0),size=(24,24),color=(0,0,255))\n"
    "cube.render();hud.render()\n"
    "w,h,rgba=tre.captureFrame()\n"
    "def pixel(x,y):return tuple(rgba[4*(y*w+x):4*(y*w+x)+3])\n"
    "center=pixel(64,48); corner=pixel(8,8)\n"
    "report('TRE_ANDROID_PIXELS '+repr((w,h,center,corner)))\n"
    "assert (w,h)==(128,96), (w,h)\n"
    "assert center[0]>220 and center[1]<20 and center[2]<20,center\n"
    "assert corner[2]>220 and corner[0]<20 and corner[1]<20,corner\n"
    "report('TRE_ANDROID_RENDER_OK')\n"
    "end=time.monotonic()+30\n"
    "touch=False;keyboard=False;mouse=False\n"
    "while tre.running() and time.monotonic()<end:\n"
    "    cube.render();hud.render();tre.flip()\n"
    "    if not keyboard and tre.keyPressed('space'):\n"
    "        keyboard=True;report('TRE_ANDROID_KEYBOARD_OK')\n"
    "    if not mouse and tre.mouseBTPressed('left'):\n"
    "        mouse=True;report('TRE_ANDROID_MOUSE_OK '+repr(tre.mousePosXY()))\n"
    "    if not touch and tre.touchPoints():\n"
    "        touch=True;report('TRE_ANDROID_TOUCH_OK '+repr(tre.touchPoints()))\n"
    "tre.quit()\n";
    const char* project=
    "import runpy\n"
    "os.chdir(project_dir)\n"
    "sys.path.insert(0,project_dir)\n"
    "sys.argv=[project_entry]\n"
    "os.environ['TRE_SAVE_DIR']=save_dir\n"
    "report('TRE_ANDROID_PROJECT_ENTRY '+project_entry)\n"
    "try:\n"
    "    runpy.run_path(project_entry,run_name='__main__',init_globals={'_tre_log':report})\n"
    "finally:\n"
    "    tre.quit()\n";
    PyObject* result=PyRun_String(setup,Py_file_input,global,global);
    if(result){Py_DECREF(result);result=PyRun_String(argc==7?project:proof,Py_file_input,global,global);}
    int rc=result?0:1;
    if(!result){
        PyObject* err=PyErr_GetRaisedException();
        PyObject* text=err?PyObject_Str(err):NULL;
        LOG("TREProbe","Python renderer proof failed: %s",text?PyUnicode_AsUTF8(text):"unknown error");
        // Preserve actionable diagnostics for an embedded game exception,
        // including AssertionError whose string may be empty.
        PyObject* tb=PyImport_ImportModule("traceback");
        PyObject* lines=(tb&&err)?PyObject_CallMethod(tb,"format_exception","O",err):NULL;
        if(lines&&PyList_Check(lines)){
            Py_ssize_t count=PyList_Size(lines);
            if(count>64)count=64;
            for(Py_ssize_t i=0;i<count;++i){
                const char* line=PyUnicode_AsUTF8(PyList_GetItem(lines,i));
                if(line)LOG("TREProbe","%.2048s",line);
            }
        }
        Py_XDECREF(lines);Py_XDECREF(tb);PyErr_Clear();
        Py_XDECREF(text);Py_XDECREF(err);
    }else{Py_DECREF(result);LOG("TREProbe","TRE Android Activity script finished");}
    if(Py_FinalizeEx()<0)rc=1;
    return rc?4:0;
}
