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
// Codes describe stable failure categories, independent of localized messages
// and function names. Keep the built-in exception class and message unchanged.
static const char *tre_code(PyObject *kind) noexcept {
    if (kind==PyExc_TypeError) return "TRE-E001";
    if (kind==PyExc_ValueError) return "TRE-E002";
    if (kind==PyExc_RuntimeError) return "TRE-E003";
    if (kind==PyExc_IndexError) return "TRE-E004";
    if (kind==PyExc_OverflowError) return "TRE-E005";
    if (kind==PyExc_KeyError) return "TRE-E006";
    if (kind==PyExc_BufferError) return "TRE-E007";
    if (kind==PyExc_ImportError) return "TRE-E008";
    if (kind==PyExc_AttributeError) return "TRE-E009";
    if (kind==PyExc_MemoryError) return "TRE-E010";
    if (kind==PyExc_OSError) return "TRE-E011";
    if (kind==PyExc_SystemError) return "TRE-E013";
    // StopIteration is control flow, not an error.
    return nullptr;
}

// Annotation is best effort (e.g. if allocation fails while reporting an
// out-of-memory error). Never replace the pending original exception with
// an error incurred while creating the metadata. Use only Stable ABI calls.
static void tre_tag(const char *code) noexcept {
    if (!code || !PyErr_Occurred()) return;
#if PY_VERSION_HEX >= 0x030C0000
    PyObject *error=PyErr_GetRaisedException();
#else
    PyObject *kind=nullptr, *error=nullptr, *trace=nullptr;
    PyErr_Fetch(&kind,&error,&trace);
    PyErr_NormalizeException(&kind,&error,&trace);
#endif
    if (error) {
        PyObject *value=PyUnicode_FromString(code);
        if (value) {
            PyObject_SetAttrString(error,"tre_code",value);
            Py_DECREF(value);
        }
        PyErr_Clear();
        // Python 3.11+ supports notes, displayed in a normal traceback.
        PyObject *note=PyObject_CallMethod(error,"add_note","s",code);
        Py_XDECREF(note);
        PyErr_Clear();
    }
#if PY_VERSION_HEX >= 0x030C0000
    PyErr_SetRaisedException(error);
#else
    PyErr_Restore(kind,error,trace);
#endif
}
static void tre_tag_kind() noexcept {
    tre_tag(tre_code(PyErr_Occurred()));
}

static void tre_error(PyObject *self, PyObject *kind, const char *message) noexcept {
    if (!strncmp(message,"TRE ",4)) {
        PyErr_SetString(kind,message);
        tre_tag(tre_code(kind));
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
    tre_tag(tre_code(kind));
}
// Retain the exception class selected by the native translator. Python
// exceptions from game code go through a different, untouched path.
static void tre_context(PyObject *self) noexcept {
    auto *kind=PyErr_Occurred();
    if (kind!=PyExc_RuntimeError && kind!=PyExc_ValueError && kind!=PyExc_IndexError &&
        kind!=PyExc_OverflowError && kind!=PyExc_TypeError) {
        tre_tag_kind();
        return;
    }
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
