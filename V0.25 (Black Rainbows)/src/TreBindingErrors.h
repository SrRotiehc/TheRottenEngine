#pragma once
// Included inside nanobind's detail namespace, only in this extension.
// Do not inspect values or call user-defined repr() to report bad input.
static void tre_usage(PyObject *self, Buffer &buf) noexcept {
    const char *name = nb_func_data(self)->name;
    PyObject *qualified = PyObject_GetAttrString(self, "__qualname__");
    const char *q = qualified ? PyUnicode_AsUTF8AndSize(qualified, nullptr) : nullptr;
    if (!q) PyErr_Clear();
    buf.put("TRE ");
    buf.put_dstr(q ? q : name);
    buf.put("() received invalid arguments. ");
    if (!strcmp(name, "renderInstances"))
        buf.put("Supply one entry per position for each optional list. ");
    else if (!strcmp(name, "addPhysics"))
        buf.put("Use a dynamic, static or kinematic body. ");
    else if (!strcmp(name, "loadModel") || !strcmp(name, "loadHud"))
        buf.put("Check the asset, coordinates and dimensions. ");
    else if (!strcmp(name, "pos") || !strcmp(name, "velocity"))
        buf.put_dstr(q && !strncmp(q,"Hud.",4) ? "Use a pair of numbers. " : "Use three numbers. ");
    else if (!strcmp(name, "attachTo"))
        buf.put("Pass a model or tre.camera as the target. ");
    else if (!strcmp(name, "loadVideo") || !strcmp(name, "loadAnimation"))
        buf.put("Use a local file path or a supported image sequence. ");
    else
        buf.put("Check the number, names and types of the arguments. ");
    buf.put("Accepted calls follow.\n");
    Py_XDECREF(qualified);
}
static void tre_error(PyObject *self, PyObject *kind, const char *message) noexcept {
    if (!strncmp(message,"TRE ",4)) {
        PyErr_SetString(kind,message);
        return;
    }
    PyObject *q=PyObject_GetAttrString(self,"__qualname__");
    if (!q) PyErr_Clear();
    if (strstr(message,"bad_cast") || strstr(message,"bad cast")) {
        message="Check the argument types and the dimensions of all coordinate lists.";
    }
    if (q) PyErr_Format(kind,"TRE %U() failed. %s",q,message);
    else PyErr_Format(kind,"TRE call failed. %s",message);
    Py_XDECREF(q);
}
// Retain the exception class selected by the native translator. Python
// exceptions from game code go through a different, untouched path.
static void tre_context(PyObject *self) noexcept {
    auto *kind=PyErr_Occurred();
    if (kind!=PyExc_RuntimeError && kind!=PyExc_ValueError && kind!=PyExc_IndexError &&
        kind!=PyExc_OverflowError && kind!=PyExc_TypeError) return;
#if PY_VERSION_HEX >= 0x030C0000
    PyObject *error=PyErr_GetRaisedException();
#else
    PyObject *original=nullptr, *trace=nullptr, *error=nullptr;
    PyErr_Fetch(&original,&error,&trace);
#endif
    PyObject *text=error ? PyObject_Str(error) : nullptr;
    const char *what=text ? PyUnicode_AsUTF8AndSize(text,nullptr) : nullptr;
    if (!what) PyErr_Clear();
    tre_error(self,kind,what?what:"Invalid native argument or state.");
    Py_XDECREF(text);
    Py_XDECREF(error);
#if PY_VERSION_HEX < 0x030C0000
    Py_XDECREF(original);
    Py_XDECREF(trace);
#endif
}
