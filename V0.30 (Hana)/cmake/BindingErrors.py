"""Customize error paths in TRE's private, static copy of the nanobind dispatcher.

Never edit the installed package. Keep successful calls and overload selection
unchanged. Verify the insertion points when updating the pinned build dependency.
"""
from pathlib import Path
import sys

source, output = map(Path, sys.argv[1:])
code = source.read_text(encoding="utf-8")


def replace(old, new, count=1):
    global code
    if code.count(old) != count:
        raise SystemExit("TRE cannot locate the nanobind diagnostics hook. Build with nanobind==3.1.0.")
    code = code.replace(old, new)


replace("static bool set_builtin_exception_status(builtin_exception &e) {",
        '#include "TreBindingErrors.h"\n\nstatic bool set_builtin_exception_status(PyObject *self, builtin_exception &e) {')
replace("set_builtin_exception_status(e)", "set_builtin_exception_status(self, e)", 6)
replace("PyErr_SetString(o, e.what());", "tre_error(self, o, e.what());")
replace("cur->translator(e, cur->payload);", "cur->translator(e, cur->payload);\n            tre_context(self);")
# Keep the actual signatures and supplied types, including future overloads.
start = code.index("    buf.put_dstr(f->name);", code.index("nb_func_error_overload(PyObject *self,"))
end = code.index("    // Mask default", start)
if "incompatible function arguments" not in code[start:end] or end-start>300:
    raise SystemExit("TRE cannot locate the overload diagnostic. Build with nanobind==3.1.0.")
code = code[:start] + "    tre_usage(self, buf);\n\n" + code[end:]
replace('buf.put("\\nInvoked with types: ");', 'buf.put("\\nReceived ");')
replace('buf.put("Unable to convert function return value to a Python "', 'buf.put("TRE could not convert the result to a Python "')
# Overload and return-conversion errors are produced directly by nanobind,
# outside both exception translation paths.
for function, tre_code in (("nb_func_error_overload(PyObject *self,", "TRE-E001"),
                           ("nb_func_error_noconvert(PyObject *self,", "TRE-E012")):
    start = code.index(function)
    end = code.index("    PyErr_SetString(PyExc_TypeError, buf.get());", start)
    insertion = end + len("    PyErr_SetString(PyExc_TypeError, buf.get());")
    code = code[:insertion] + f'\n    tre_tag("{tre_code}");' + code[insertion:]
replace('"1024) keyword arguments.");', '"1024) keyword arguments.");\n        tre_tag("TRE-E001");')
replace('"could not be translated!");', '"could not be translated!");\n    tre_tag("TRE-E013");')

replace('"nanobind::detail::nb_func_vectorcall(): too many (> "', '"TRE received too many (> "')
if not output.exists() or output.read_text(encoding="utf-8") != code:
    output.write_text(code, encoding="utf-8")
