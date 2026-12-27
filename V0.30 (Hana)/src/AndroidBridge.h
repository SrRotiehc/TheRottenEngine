#pragma once
#ifdef __ANDROID__
#include <jni.h>
#include <SDL2/SDL_system.h>
// JNI local references must be released on SDL's long-lived game thread.
inline py::bytes androidRequest(const std::string& action,const py::bytes& data){
    auto* env=static_cast<JNIEnv*>(SDL_AndroidGetJNIEnv());
    if(!env || env->PushLocalFrame(8)<0)throw std::runtime_error("Android JNI unavailable");
    struct Frame {JNIEnv* env; ~Frame(){if(env->ExceptionCheck())env->ExceptionClear();env->PopLocalFrame(nullptr);}} frame{env};
    auto activity=static_cast<jobject>(SDL_AndroidGetActivity());
    if(!activity || data.size()>65536)throw std::runtime_error("Android Activity unavailable or request too large");
    auto method=env->GetMethodID(env->GetObjectClass(activity),"treRequest","(Ljava/lang/String;[B)[B");
    if(!method)throw std::runtime_error("Update the Android TRE Activity");
    auto key=env->NewStringUTF(action.c_str());
    auto value=env->NewByteArray(jsize(data.size()));
    if(!key||!value)throw std::runtime_error("Android request allocation failed");
    if(data.size())env->SetByteArrayRegion(value,0,jsize(data.size()),reinterpret_cast<const jbyte*>(data.c_str()));
    auto result=static_cast<jbyteArray>(env->CallObjectMethod(activity,method,key,value));
    if(env->ExceptionCheck() || !result)throw std::runtime_error("Android Activity request failed");
    std::string bytes(env->GetArrayLength(result),'\0');
    env->GetByteArrayRegion(result,0,jsize(bytes.size()),reinterpret_cast<jbyte*>(bytes.data()));
    return py::bytes(bytes.data(),bytes.size());
}
#endif
