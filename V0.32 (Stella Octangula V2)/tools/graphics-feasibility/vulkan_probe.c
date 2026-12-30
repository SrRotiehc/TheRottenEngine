/*
 * Read-only Vulkan feasibility probe. Requires Vulkan SDK headers at build.
 * Dynamically loads the platform loader; does not create a logical device,
 * queue, swapchain, shader, GPU workload or modify driver settings.
 */
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
# include <windows.h>
static HMODULE loader;
static PFN_vkGetInstanceProcAddr load_loader(void) {
    loader=LoadLibraryExW(L"vulkan-1.dll",NULL,LOAD_LIBRARY_SEARCH_SYSTEM32);
    return loader?(PFN_vkGetInstanceProcAddr)GetProcAddress(loader,"vkGetInstanceProcAddr"):NULL;
}
static void unload_loader(void) { if(loader)FreeLibrary(loader); }
#else
# include <dlfcn.h>
static void* loader;
static PFN_vkGetInstanceProcAddr load_loader(void) {
    loader=dlopen("libvulkan.so.1",RTLD_NOW|RTLD_LOCAL);
    return loader?(PFN_vkGetInstanceProcAddr)dlsym(loader,"vkGetInstanceProcAddr"):NULL;
}
static void unload_loader(void) { if(loader)dlclose(loader); }
#endif

static int ext(const VkExtensionProperties* props,uint32_t n,const char* name) {
    for(uint32_t i=0;i<n;++i)if(strcmp(props[i].extensionName,name)==0)return 1;
    return 0;
}
static const char* yes(int value){return value?"yes":"no";}
static const char* kind(VkPhysicalDeviceType t){
    switch(t){
        case VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU:return "integrated";
        case VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU:return "discrete";
        case VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU:return "virtual";
        case VK_PHYSICAL_DEVICE_TYPE_CPU:return "CPU/software";
        default:return "other";
    }
}
static void append(VkBaseOutStructure** tail,void* next){
    (*tail)->pNext=(VkBaseOutStructure*)next;
    *tail=(VkBaseOutStructure*)next;
}

int main(void){
    PFN_vkGetInstanceProcAddr get=load_loader();
    if(!get){puts("VULKAN_PROBE status=loader_unavailable");unload_loader();return 2;}
    PFN_vkEnumerateInstanceVersion version=(PFN_vkEnumerateInstanceVersion)get(VK_NULL_HANDLE,"vkEnumerateInstanceVersion");
    PFN_vkCreateInstance create=(PFN_vkCreateInstance)get(VK_NULL_HANDLE,"vkCreateInstance");
    uint32_t loaderVersion=VK_API_VERSION_1_0;
    if(version && version(&loaderVersion)!=VK_SUCCESS){
        puts("VULKAN_PROBE status=loader_version_query_failed");unload_loader();return 2;
    }
    printf("loader_api=%u.%u.%u\n",VK_API_VERSION_MAJOR(loaderVersion),VK_API_VERSION_MINOR(loaderVersion),VK_API_VERSION_PATCH(loaderVersion));
    if(!create){puts("VULKAN_PROBE status=loader_invalid");unload_loader();return 2;}
    uint32_t api=loaderVersion<VK_API_VERSION_1_3?loaderVersion:VK_API_VERSION_1_3;
    VkApplicationInfo app={0};
    app.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO;
    app.pApplicationName="TRE local read-only graphics probe";
    app.apiVersion=api;
    VkInstanceCreateInfo ci={0};
    ci.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;ci.pApplicationInfo=&app;
    VkInstance instance=VK_NULL_HANDLE;
    VkResult result=create(&ci,NULL,&instance);
    if(result!=VK_SUCCESS){
        printf("VULKAN_PROBE status=instance_creation_failed vk_result=%d\n",(int)result);
        unload_loader();return 3;
    }
#define INSTANCE_FN(name) PFN_##name name=(PFN_##name)get(instance,#name)
    INSTANCE_FN(vkDestroyInstance);
    INSTANCE_FN(vkEnumeratePhysicalDevices);
    INSTANCE_FN(vkGetPhysicalDeviceProperties);
    INSTANCE_FN(vkGetPhysicalDeviceQueueFamilyProperties);
    INSTANCE_FN(vkGetPhysicalDeviceMemoryProperties);
    INSTANCE_FN(vkEnumerateDeviceExtensionProperties);
    INSTANCE_FN(vkGetPhysicalDeviceFeatures2);
    if(!vkDestroyInstance || !vkEnumeratePhysicalDevices || !vkGetPhysicalDeviceProperties ||
       !vkGetPhysicalDeviceQueueFamilyProperties || !vkGetPhysicalDeviceMemoryProperties || !vkEnumerateDeviceExtensionProperties){
        puts("VULKAN_PROBE status=instance_dispatch_failed");
        if(vkDestroyInstance)vkDestroyInstance(instance,NULL);
        unload_loader();return 3;
    }
    VkPhysicalDevice* devices=NULL;
    uint32_t count=0;
    // Vulkan may return INCOMPLETE if the count changes between calls.
    result=VK_INCOMPLETE;
    for(int attempt=0;attempt<4 && result==VK_INCOMPLETE;++attempt){
        free(devices);devices=NULL;
        result=vkEnumeratePhysicalDevices(instance,&count,NULL);
        if(result!=VK_SUCCESS || !count)break;
        devices=calloc(count,sizeof(*devices));
        if(!devices){result=VK_ERROR_OUT_OF_HOST_MEMORY;break;}
        result=vkEnumeratePhysicalDevices(instance,&count,devices);
    }
    if(result!=VK_SUCCESS || !count){
        printf("VULKAN_PROBE status=%s vk_result=%d devices=%u\n",
               result==VK_SUCCESS?"no_devices":"enumeration_failed",(int)result,count);
        free(devices);vkDestroyInstance(instance,NULL);unload_loader();
        return result==VK_SUCCESS?0:3;
    }
    printf("physical_devices=%u\n",count);
    int failed=0;
    for(uint32_t i=0;i<count;++i){
        VkPhysicalDevice d=devices[i];
        VkPhysicalDeviceProperties prop;
        vkGetPhysicalDeviceProperties(d,&prop);
        printf("device[%u] name=%s\n",i,prop.deviceName);
        printf("  type=%s vendor=0x%04x device=0x%04x api=%u.%u.%u driver_raw=%u\n",
               kind(prop.deviceType),prop.vendorID,prop.deviceID,VK_API_VERSION_MAJOR(prop.apiVersion),
               VK_API_VERSION_MINOR(prop.apiVersion),VK_API_VERSION_PATCH(prop.apiVersion),prop.driverVersion);
        VkPhysicalDeviceMemoryProperties memory;
        vkGetPhysicalDeviceMemoryProperties(d,&memory);
        VkDeviceSize local=0;
        for(uint32_t k=0;k<memory.memoryHeapCount;++k)
            if(memory.memoryHeaps[k].flags&VK_MEMORY_HEAP_DEVICE_LOCAL_BIT)local+=memory.memoryHeaps[k].size;
        printf("  device_local_heap_mib=%llu (not free memory)\n",(unsigned long long)(local/(1024*1024)));
        uint32_t queues=0,graphics=0,compute=0,dedicatedCompute=0;
        vkGetPhysicalDeviceQueueFamilyProperties(d,&queues,NULL);
        VkQueueFamilyProperties* q=calloc(queues,sizeof(*q));
        if(queues && !q){puts("  queue_query=allocation_failed");failed=1;continue;}
        if(q)vkGetPhysicalDeviceQueueFamilyProperties(d,&queues,q);
        for(uint32_t k=0;k<queues;++k){
            if(q[k].queueFlags&VK_QUEUE_GRAPHICS_BIT)graphics+=q[k].queueCount;
            if(q[k].queueFlags&VK_QUEUE_COMPUTE_BIT){
                compute+=q[k].queueCount;
                if(!(q[k].queueFlags&VK_QUEUE_GRAPHICS_BIT))dedicatedCompute+=q[k].queueCount;
            }
        }
        free(q);
        printf("  graphics_queues=%u compute_queues=%u compute_only_queues=%u max_compute_workgroup_invocations=%u\n",
               graphics,compute,dedicatedCompute,prop.limits.maxComputeWorkGroupInvocations);

        VkExtensionProperties* extensions=NULL;
        uint32_t n=0;
        result=VK_INCOMPLETE;
        for(int attempt=0;attempt<4 && result==VK_INCOMPLETE;++attempt){
            free(extensions);extensions=NULL;
            result=vkEnumerateDeviceExtensionProperties(d,NULL,&n,NULL);
            if(result!=VK_SUCCESS || !n)break;
            extensions=calloc(n,sizeof(*extensions));
            if(!extensions){result=VK_ERROR_OUT_OF_HOST_MEMORY;break;}
            result=vkEnumerateDeviceExtensionProperties(d,NULL,&n,extensions);
        }
        if(result!=VK_SUCCESS){
            printf("  extension_query_failed=%d\n",(int)result);free(extensions);failed=1;continue;
        }
        const char* names[]={
            VK_KHR_SWAPCHAIN_EXTENSION_NAME,
            VK_KHR_DEFERRED_HOST_OPERATIONS_EXTENSION_NAME,
            VK_KHR_ACCELERATION_STRUCTURE_EXTENSION_NAME,
            VK_KHR_RAY_TRACING_PIPELINE_EXTENSION_NAME,
            VK_KHR_RAY_QUERY_EXTENSION_NAME,
            VK_KHR_BUFFER_DEVICE_ADDRESS_EXTENSION_NAME,
            VK_EXT_DESCRIPTOR_INDEXING_EXTENSION_NAME,
            VK_KHR_SPIRV_1_4_EXTENSION_NAME,
            VK_KHR_SHADER_FLOAT_CONTROLS_EXTENSION_NAME,
            VK_KHR_SHADER_FLOAT16_INT8_EXTENSION_NAME,
            VK_KHR_TIMELINE_SEMAPHORE_EXTENSION_NAME,
            VK_KHR_SYNCHRONIZATION_2_EXTENSION_NAME,
            VK_KHR_DYNAMIC_RENDERING_EXTENSION_NAME,
        };
        for(size_t k=0;k<sizeof(names)/sizeof(names[0]);++k)
            printf("  extension.%s=%s\n",names[k],yes(ext(extensions,n,names[k])));
        if(api<VK_API_VERSION_1_1 || !vkGetPhysicalDeviceFeatures2){
            puts("  feature_query=unavailable (requires Vulkan 1.1 instance)");
            free(extensions);continue;
        }

        VkPhysicalDeviceFeatures2 f={0};f.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2;
        VkPhysicalDeviceVulkan12Features v12={0};v12.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES;
        VkPhysicalDeviceVulkan13Features v13={0};v13.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES;
        VkPhysicalDeviceBufferDeviceAddressFeatures bda={0};bda.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES;
        VkPhysicalDeviceAccelerationStructureFeaturesKHR accel={0};accel.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR;
        VkPhysicalDeviceRayTracingPipelineFeaturesKHR rayPipeline={0};rayPipeline.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_PIPELINE_FEATURES_KHR;
        VkPhysicalDeviceRayQueryFeaturesKHR rayQuery={0};rayQuery.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR;
        VkPhysicalDeviceShaderFloat16Int8Features fp16={0};fp16.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES;
        VkPhysicalDeviceTimelineSemaphoreFeatures timeline={0};timeline.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_TIMELINE_SEMAPHORE_FEATURES;
        VkPhysicalDeviceSynchronization2Features sync2={0};sync2.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SYNCHRONIZATION_2_FEATURES;
        VkPhysicalDeviceDynamicRenderingFeatures dynamic={0};dynamic.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DYNAMIC_RENDERING_FEATURES;
        VkBaseOutStructure* tail=(VkBaseOutStructure*)&f;
        int core12=api>=VK_API_VERSION_1_2 && prop.apiVersion>=VK_API_VERSION_1_2;
        int core13=api>=VK_API_VERSION_1_3 && prop.apiVersion>=VK_API_VERSION_1_3;
        if(core12)append(&tail,&v12);
        else{
            if(ext(extensions,n,VK_KHR_BUFFER_DEVICE_ADDRESS_EXTENSION_NAME))append(&tail,&bda);
            if(ext(extensions,n,VK_KHR_SHADER_FLOAT16_INT8_EXTENSION_NAME))append(&tail,&fp16);
            if(ext(extensions,n,VK_KHR_TIMELINE_SEMAPHORE_EXTENSION_NAME))append(&tail,&timeline);
        }
        if(core13)append(&tail,&v13);
        else{
            if(ext(extensions,n,VK_KHR_SYNCHRONIZATION_2_EXTENSION_NAME))append(&tail,&sync2);
            if(ext(extensions,n,VK_KHR_DYNAMIC_RENDERING_EXTENSION_NAME))append(&tail,&dynamic);
        }
        if(ext(extensions,n,VK_KHR_ACCELERATION_STRUCTURE_EXTENSION_NAME))append(&tail,&accel);
        if(ext(extensions,n,VK_KHR_RAY_TRACING_PIPELINE_EXTENSION_NAME))append(&tail,&rayPipeline);
        if(ext(extensions,n,VK_KHR_RAY_QUERY_EXTENSION_NAME))append(&tail,&rayQuery);
        vkGetPhysicalDeviceFeatures2(d,&f);
        printf("  feature.bufferDeviceAddress=%s\n",yes(core12?v12.bufferDeviceAddress:bda.bufferDeviceAddress));
        printf("  feature.shaderFloat16=%s\n",yes(core12?v12.shaderFloat16:fp16.shaderFloat16));
        printf("  feature.timelineSemaphore=%s\n",yes(core12?v12.timelineSemaphore:timeline.timelineSemaphore));
        printf("  feature.synchronization2=%s\n",yes(core13?v13.synchronization2:sync2.synchronization2));
        printf("  feature.dynamicRendering=%s\n",yes(core13?v13.dynamicRendering:dynamic.dynamicRendering));
        printf("  feature.accelerationStructure=%s\n",yes(accel.accelerationStructure));
        printf("  feature.rayTracingPipeline=%s\n",yes(rayPipeline.rayTracingPipeline));
        printf("  feature.rayQuery=%s\n",yes(rayQuery.rayQuery));
        printf("  feature.shaderInt64=%s\n",yes(f.features.shaderInt64));
        printf("  feature.shaderStorageImageExtendedFormats=%s\n",yes(f.features.shaderStorageImageExtendedFormats));
        free(extensions);
    }
    free(devices);vkDestroyInstance(instance,NULL);unload_loader();
    printf("VULKAN_PROBE status=%s\n",failed?"partial_query":"ok");
    return failed?4:0;
}
