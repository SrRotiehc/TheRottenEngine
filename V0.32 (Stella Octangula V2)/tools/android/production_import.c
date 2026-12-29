#include <Python.h>
#include <stdio.h>
int main(int argc,char** argv){
 if(argc!=3)return 2;
 PyConfig config;PyConfig_InitIsolatedConfig(&config);
 PyStatus st=PyConfig_SetBytesString(&config,&config.home,argv[1]);
 if(!PyStatus_Exception(st))st=PyConfig_SetBytesString(&config,&config.program_name,argv[0]);
 if(!PyStatus_Exception(st))st=Py_InitializeFromConfig(&config);
 PyConfig_Clear(&config);if(PyStatus_Exception(st))Py_ExitStatusException(st);
 PyObject* path=PySys_GetObject("path"),*dir=PyUnicode_FromString(argv[2]);
 if(!path||!dir||PyList_Insert(path,0,dir)<0){PyErr_Print();return 3;}Py_DECREF(dir);
 const char* code=
 "import tre\n"
 "assert tre.__version__ == '0.32'\n"
 "assert all(callable(getattr(tre,key)) for key in ('start','loadModel','loadHud','loadText3D','renderVolume','createRenderTarget','raycast'))\n"
 "assert isinstance(tre.setGPU(), list)\n"
 "try:\n"
 "    tre.setGPU('discrete')\n"
 "except ValueError:\n"
 "    pass\n"
 "else:\n"
 "    raise AssertionError('desktop GPU selection accepted on Android')\n"
 "assert not tre.running()\n";
 int rc=PyRun_SimpleString(code);
 if(!rc)puts("TRE_ANDROID_PRODUCTION_IMPORT_OK");
 if(Py_FinalizeEx()<0)rc=1;
 return rc?4:0;
}
