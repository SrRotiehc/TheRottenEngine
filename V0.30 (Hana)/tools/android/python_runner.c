/* Isolated adb-shell embedding probe, not an Android app or SDL launcher.
 * Usage: python_runner /path/to/CPython/prefix /path/to/probe/extensions */
#include <Python.h>
#include <stdio.h>
#include <math.h>

int main(int argc,char** argv) {
    if(argc!=3) { fprintf(stderr,"Usage: python_runner PYTHON_PREFIX PROBE_DIRECTORY\n");return 2; }
    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    PyStatus status=PyConfig_SetBytesString(&config,&config.home,argv[1]);
    if(!PyStatus_Exception(status))
        status=PyConfig_SetBytesString(&config,&config.program_name,argv[0]);
    if(!PyStatus_Exception(status))status=Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if(PyStatus_Exception(status))Py_ExitStatusException(status);
    PyObject* path=PySys_GetObject("path");
    PyObject* dir=PyUnicode_FromString(argv[2]);
    if(!path || !dir || PyList_Insert(path,0,dir)<0) {
        Py_XDECREF(dir);PyErr_Print();Py_FinalizeEx();return 3;
    }
    Py_DECREF(dir);
    PyObject* m=PyImport_ImportModule("tre_android_probe");
    PyObject* values=m?PyObject_CallMethod(m,"physics_smoke",NULL):NULL;
    int ok=0;
    if(values && PyTuple_Check(values) && PyTuple_Size(values)==3) {
        double y=PyFloat_AsDouble(PyTuple_GetItem(values,0));
        double velocity=PyFloat_AsDouble(PyTuple_GetItem(values,1));
        double ray=PyFloat_AsDouble(PyTuple_GetItem(values,2));
        ok=!PyErr_Occurred() && fabs(y-.5)<1e-5 && fabs(velocity)<1e-5 && fabs(ray-2.)<1e-5;
        if(ok)printf("ANDROID_CPYTHON_PHYSICS_OK %.9f %.9f %.9f\n",y,velocity,ray);
    }
    if(!ok && PyErr_Occurred())PyErr_Print();
    Py_XDECREF(values);Py_XDECREF(m);
    if(Py_FinalizeEx()<0)ok=0;
    return ok?0:4;
}
