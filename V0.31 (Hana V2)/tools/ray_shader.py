"""Build or check the Vulkan 1.2 compute variant of the TRE ray shader."""
import argparse
import ctypes as c
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "src"
source = (root / "RayShader.h").read_text(encoding="utf-8").split('R"GLSL(')[1].split(')GLSL"')[0]
source = source.replace("#version 330 core", "#version 460\n#define TRE_VK 1").encode()
path = root / "RayQuery.spv"


def compile_spirv():
    shader = c.CDLL("libshaderc.so.1")
    ptr, sz, string, num = c.c_void_p, c.c_size_t, c.c_char_p, c.c_int

    def bind(name, result, *args):
        call = getattr(shader, "shaderc_" + name)
        call.restype, call.argtypes = result, args
        return call

    compiler = bind("compiler_initialize", ptr)()
    options = bind("compile_options_initialize", ptr)()
    result = None
    try:
        if not compiler or not options:
            raise RuntimeError("shaderc initialization failed")
        bind("compile_options_set_target_env", None, ptr, num, num)(options, 0, (1 << 22) | (2 << 12))
        compile_shader = bind("compile_into_spv", ptr, ptr, string, sz, num, string, string, ptr)
        result = compile_shader(compiler, source, len(source), 2, b"RayQuery.comp", b"main", options)
        if not result or bind("result_get_compilation_status", num, ptr)(result):
            raise RuntimeError(bind("result_get_error_message", string, ptr)(result) if result else "compile failed")
        return c.string_at(bind("result_get_bytes", ptr, ptr)(result), bind("result_get_length", sz, ptr)(result))
    finally:
        if result:
            bind("result_release", None, ptr)(result)
        bind("compile_options_release", None, ptr)(options)
        bind("compiler_release", None, ptr)(compiler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--source", type=Path, help="Write standalone compute GLSL instead")
    parser.add_argument("--header", type=Path, help="Embed the checked-in shader for a native build")
    args = parser.parse_args()
    if args.header:
        import struct
        data = path.read_bytes()
        words = struct.unpack("<%dI" % (len(data)//4),data)
        if words[0] != 0x07230203:
            raise ValueError("Invalid RayQuery.spv")
        args.header.write_text("constexpr unsigned treRayCode[]={\n" +
            "\n".join(",".join(hex(w) for w in words[i:i+12])+"," for i in range(0,len(words),12)) +
            "\n};\n", encoding="ascii")
    elif args.source:
        args.source.write_bytes(source)
    elif args.check:
        if path.read_bytes() != compile_spirv():
            raise SystemExit("Rebuild RayQuery.spv with matching shaderc")
    else:
        path.write_bytes(compile_spirv())
