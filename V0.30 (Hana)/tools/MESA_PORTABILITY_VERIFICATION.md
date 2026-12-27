# Portable Mesa runtime — Windows verification

**Result: PASS** for the explicit, optional Windows x64 Mesa/llvmpipe fallback.

- Tested candidate source: `c61f60730e6b3c808ab130d99cad9ab88de03784`, derived from Hana base `b6e8c91e894dc479127dad8919c15bcc51bdf8d2`.
- GitHub Actions [run 52030186921](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52030186921), [Windows job 160874504791](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52030186921/job/160874504791), all steps successful.
- The [frozen lock](mesa-portable/mesa-lock.json) uses exact official MSYS2 package versions, SHA-256 archive and detached-signature hashes, and source-package references. Every detached signature was accepted only at full or ultimate trust using the isolated copy of the official MSYS2 public keyring.
- The runtime is assembled privately from these packages, selecting the WGL loader, Gallium and actual PE import closure, with no proprietary GPU driver, system install, registry mutation or global PATH change. The [assembly and source acquisition guide](mesa-portable/README.md) describes local use and the remaining responsibilities when redistributing.
- The full [verified runtime provenance](MESA_PORTABILITY_PROVENANCE.json) records all 16 DLL hashes, 14 package owners, original notice paths and hashes, actual PE imports and host-system dependencies. The previous stage independently generated equal lock and provenance JSON.
- Real user entry-point test: `tests/mesa_bundle.py` packaged a game using the normal desktop bundler, extracted it at a Unicode path, stripped PATH to System32, deliberately selected the package-local Mesa DLL, created an OpenGL context, rendered a real cube, flipped and quit. The Windows module API checked that the exact bundle-local `mesa/opengl32.dll` was loaded. The game reported `llvmpipe (LLVM 23.1.8, 256 bits)` and the expected exit status 17.
- Test log markers:

```text
MESA_PACKAGE_SIGNATURES_OK 20
MESA_PORTABLE_STAGE_OK 16 DLLs 14 package owners
MESA_BUNDLE_STRUCTURE_OK
PACKAGED_MESA_RENDER_OK llvmpipe (LLVM 23.1.8, 256 bits) <package-local path>
MESA_BUNDLE_RENDER_OK
```

Only the metadata evidence artifact [17944351406](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52030186921/artifacts/17944351406) was uploaded. No engine/Mesa binary package or source archive was published.

## Selected package owners

| Component | Exact version | MSYS2 package license metadata | Matching source archive |
|---|---|---|---|
| `gettext-runtime` | `1.0-1` | spdx:GPL-3.0-or-later AND LGPL-2.1-or-later | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-gettext-1.0-1.src.tar.zst) |
| `libffi` | `3.8.3-1` | spdx:MIT | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-libffi-3.8.3-1.src.tar.zst) |
| `libgcc` | `16.2.0-9` | spdx:GPL-3.0-or-later WITH GCC-exception-3.1 AND GFDL-1.3-or-later | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-gcc-16.2.0-9.src.tar.zst) |
| `libiconv` | `1.19.1-1` | spdx:LGPL-2.1-or-later documentation:spdx:GPL-3.0-or-later | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-libiconv-1.19.1-1.src.tar.zst) |
| `libstdc++` | `16.2.0-9` | spdx:GPL-3.0-or-later WITH GCC-exception-3.1 AND GFDL-1.3-or-later | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-gcc-16.2.0-9.src.tar.zst) |
| `libsystre` | `1.0.2-3` | spdx:BSD-2-Clause | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-libsystre-1.0.2-3.src.tar.zst) |
| `libtre` | `0.9.0-2` | BSD | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-libtre-0.9.0-2.src.tar.zst) |
| `libwinpthread` | `14.0.0.r777.g38da246f8-2` | spdx:MIT AND BSD-3-Clause | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-winpthreads-14.0.0.r777.g38da246f8-2.src.tar.zst) |
| `libxml2` | `2.15.4-3` | spdx:MIT | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-libxml2-2.15.4-3.src.tar.zst) |
| `llvm-libs` | `23.1.8-1` | spdx:Apache-2.0 WITH LLVM-exception | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-llvm-23.1.8-1.src.tar.zst) |
| `mesa` | `26.3.3-1` | spdx:MIT | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-mesa-26.3.3-1.src.tar.zst) |
| `spirv-tools` | `3~1.4.370.0-1` | spdx:Apache-2.0 | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-spirv-tools-3~1.4.370.0-1.src.tar.zst) |
| `zlib` | `1.4-3` | spdx:Zlib | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-zlib-1.4-3.src.tar.zst) |
| `zstd` | `1.6.0-1` | spdx:BSD-3-Clause OR GPL-2.0-or-later | [Source archive](https://mirror.msys2.org/mingw/sources/mingw-w64-zstd-1.6.0-1.src.tar.zst) |

License identifiers above are package metadata, not a determination of each
individual file's licensing terms. Preserve the original notices and obtain
complete corresponding source for copyleft components before redistribution:
notably the LGPL internationalization/conversion DLLs and the GCC runtime
DLLs with GCC Runtime Library Exception. Exact source acquisition instructions
are in the assembly guide. The local test did not convey a binary distribution
to third parties, collect complete corresponding source archives, or provide
legal certification of a downstream distributor's compliance.

This is a tested software fallback on a Windows x64 CI environment, not a
guarantee of performance, all CPU/GPU compatibility, support for every Windows
release, or a substitute for an official hardware driver. It does not change
the existing Linux system-driver path or add GLES/Android/WebGL compatibility.
