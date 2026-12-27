// Native launcher for a trusted, extracted TRE desktop game bundle.
// Uses the Microsoft CRT command-line escaping convention and CreateProcessW
// directly; no shell, PATH search, external download or registry modification.
#include <windows.h>
#include <filesystem>
#include <array>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
namespace fs=std::filesystem;

fs::path executableDirectory() {
    std::vector<wchar_t> buffer(512);
    while (buffer.size()<=32768) {
        DWORD n=GetModuleFileNameW(nullptr,buffer.data(),static_cast<DWORD>(buffer.size()));
        if (!n) throw std::runtime_error("Cannot determine launcher directory.");
        if (n<buffer.size()) return fs::path(std::wstring(buffer.data(),n)).parent_path();
        buffer.resize(buffer.size()*2);
    }
    throw std::runtime_error("Launcher path too long.");
}

// Every argument is quoted, including an empty argument. Backslashes before
// literal quotes are doubled plus one; trailing backslashes before the closing
// quote are doubled. A literal percent, ampersand etc. is never a shell token.
std::wstring quote(const std::wstring& argument) {
    std::wstring result=L"\"";
    std::size_t slashes=0;
    for (wchar_t c:argument) {
        if (c==L'\\') {
            ++slashes;
            continue;
        }
        result.append(c==L'"'?2*slashes+1:slashes,L'\\');
        result+=c;
        slashes=0;
    }
    result.append(2*slashes,L'\\');
    result+=L'"';
    return result;
}

bool file(const fs::path& path) {
    DWORD flags=GetFileAttributesW(path.c_str());
    return flags!=INVALID_FILE_ATTRIBUTES && !(flags&FILE_ATTRIBUTE_DIRECTORY);
}

bool directory(const fs::path& path) {
    DWORD flags=GetFileAttributesW(path.c_str());
    return flags!=INVALID_FILE_ATTRIBUTES && (flags&FILE_ATTRIBUTE_DIRECTORY);
}

// Only inherit three explicitly duplicated standard streams, never unrelated
// inheritable handles the launcher's parent may have supplied.
class InheritedStreams {
    std::array<HANDLE,3> handles{};
    std::vector<unsigned char> attributes;
    bool ready=false;
    [[noreturn]] static void error(const char* message) {
        const DWORD code=GetLastError();
        throw std::runtime_error(std::string(message)+" (Windows error "+std::to_string(code)+").");
    }
    void release() noexcept {
        if (ready) DeleteProcThreadAttributeList(info.lpAttributeList);
        ready=false;
        for (HANDLE handle:handles) if (handle && handle!=INVALID_HANDLE_VALUE) CloseHandle(handle);
        handles.fill(nullptr);
    }
public:
    STARTUPINFOEXW info{};
    InheritedStreams() {
        try {
            const std::array<DWORD,3> ids={STD_INPUT_HANDLE,STD_OUTPUT_HANDLE,STD_ERROR_HANDLE};
            for (std::size_t i=0;i<handles.size();++i) {
                HANDLE original=GetStdHandle(ids[i]);
                if (original && original!=INVALID_HANDLE_VALUE) {
                    if (!DuplicateHandle(GetCurrentProcess(),original,GetCurrentProcess(),&handles[i],
                            0,TRUE,DUPLICATE_SAME_ACCESS))
                        error("Cannot duplicate the launcher's standard stream");
                } else {
                    SECURITY_ATTRIBUTES security{static_cast<DWORD>(sizeof(SECURITY_ATTRIBUTES)),nullptr,TRUE};
                    handles[i]=CreateFileW(L"NUL",i?GENERIC_WRITE:GENERIC_READ,
                            FILE_SHARE_READ|FILE_SHARE_WRITE,&security,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
                    if (handles[i]==INVALID_HANDLE_VALUE) error("Cannot open a missing standard stream");
                }
            }
            SIZE_T bytes=0;
            InitializeProcThreadAttributeList(nullptr,1,0,&bytes);
            if (!bytes) error("Cannot size the child handle list");
            attributes.resize(bytes);
            info.lpAttributeList=reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(attributes.data());
            if (!InitializeProcThreadAttributeList(info.lpAttributeList,1,0,&bytes))
                error("Cannot initialize the child handle list");
            ready=true;
            if (!UpdateProcThreadAttribute(info.lpAttributeList,0,PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                    handles.data(),handles.size()*sizeof(HANDLE),nullptr,nullptr))
                error("Cannot set the child handle list");
            info.StartupInfo.cb=static_cast<DWORD>(sizeof(info));
            info.StartupInfo.dwFlags=STARTF_USESTDHANDLES;
            info.StartupInfo.hStdInput=handles[0];
            info.StartupInfo.hStdOutput=handles[1];
            info.StartupInfo.hStdError=handles[2];
        } catch (...) { release(); throw; }
    }
    ~InheritedStreams() { release(); }
    InheritedStreams(const InheritedStreams&)=delete;
    InheritedStreams& operator=(const InheritedStreams&)=delete;
};
}

int wmain(int argc,wchar_t** argv) {
    try {
        const auto root=executableDirectory();
        const auto runtime=root/L"runtime"/L"python.exe";
        const auto launcher=root/L"launch.py";
        const auto app=root/L"app";
        if (!file(runtime) || !file(launcher) || !directory(app)) {
            std::wcerr<<L"TRE launcher: missing runtime/python.exe, launch.py, or app directory beside this executable.\n";
            return 2;
        }
        // Check prerequisites before a missing CRT can stop python.exe
        // itself. Never search the working directory or modify the OS.
        std::array<wchar_t,32768> system{};
        auto length=GetSystemDirectoryW(system.data(),static_cast<UINT>(system.size()));
        if(!file(app/L"SDL2.dll")){
            std::wcerr<<L"TRE launcher: missing app/SDL2.dll. Re-extract this package.\n";
            return 2;
        }
        constexpr const wchar_t* required[]={
            L"msvcp140.dll",L"msvcp140_2.dll",L"vcruntime140.dll",
#if defined(_M_X64)
            L"vcruntime140_1.dll",
#endif
        };
        for(const auto* dll:required){
            if(file(runtime.parent_path()/dll) || file(app/dll) ||
               (length && length<system.size() && file(fs::path(system.data())/dll)))continue;
            std::wcerr<<L"TRE launcher: missing "<<dll<<L". Install the matching Microsoft Visual C++ v14 Redistributable.\n";
            return 2;
        }
        std::wstring command=quote(runtime.native())+L" -I "+quote(launcher.native());
        for (int i=1;i<argc;++i) {
            command+=L' ';
            command+=quote(argv[i]);
        }
        if (command.size()>=32767) {
            std::wcerr<<L"TRE launcher: command line exceeds the Windows limit.\n";
            return 2;
        }

        PROCESS_INFORMATION child{};
        {
            InheritedStreams streams;
            // An explicit application path disables ambiguous executable lookup.
            // The child's working directory contains the original game assets.
            if (!CreateProcessW(runtime.c_str(),command.data(),nullptr,nullptr,TRUE,
                    EXTENDED_STARTUPINFO_PRESENT,nullptr,app.c_str(),&streams.info.StartupInfo,&child)) {
                const DWORD code=GetLastError();
                std::wcerr<<L"TRE launcher: cannot open bundled Python (Windows error "<<code<<L").\n";
                return 3;
            }
        }
        CloseHandle(child.hThread);
        DWORD code=3;
        if (WaitForSingleObject(child.hProcess,INFINITE)!=WAIT_OBJECT_0 ||
            !GetExitCodeProcess(child.hProcess,&code)) {
            const DWORD error=GetLastError();
            std::wcerr<<L"TRE launcher: could not obtain game exit status (Windows error "<<error<<L").\n";
            code=3;
        }
        CloseHandle(child.hProcess);
        // Preserve the entire Windows process status, including nonzero codes.
        ExitProcess(code);
    } catch (const std::exception& error) {
        std::cerr<<"TRE launcher: "<<error.what()<<'\n';
        return 3;
    }
}
