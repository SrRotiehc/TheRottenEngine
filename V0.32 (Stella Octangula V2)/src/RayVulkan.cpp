// Optional desktop Vulkan 1.2 compute path. No link-time dependency on the
// Vulkan loader. Keep all Vulkan handles out of the GL and Python headers.
#include "RayHardware.h"
#include <cstring>
#include <memory>
#include <unordered_map>
#include <unordered_set>
#ifdef _WIN32
#include <windows.h>
#else
#include <dlfcn.h>
#endif
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan_core.h>
#include "TreRayQuery.h"

namespace blue::hardware {
namespace {
void check(VkResult r,const char* op){
    if(r!=VK_SUCCESS)throw std::runtime_error(std::string("TRE Vulkan ")+op+" failed ("+std::to_string(r)+").");
}
#define INSTANCE_CALLS(X) X(DestroyInstance) X(EnumeratePhysicalDevices) X(GetPhysicalDeviceProperties2) \
    X(GetPhysicalDeviceFeatures2) X(GetPhysicalDeviceMemoryProperties) X(GetPhysicalDeviceQueueFamilyProperties) \
    X(EnumerateDeviceExtensionProperties) X(CreateDevice) X(GetDeviceProcAddr)
#define DEVICE_CALLS(X) X(DestroyDevice) X(GetDeviceQueue) X(DeviceWaitIdle) X(CreateBuffer) X(DestroyBuffer) \
    X(AllocateMemory) X(FreeMemory) X(BindBufferMemory) X(MapMemory) X(UnmapMemory) X(GetBufferMemoryRequirements) \
    X(GetBufferDeviceAddress) X(CreateCommandPool) X(DestroyCommandPool) X(AllocateCommandBuffers) \
    X(BeginCommandBuffer) X(EndCommandBuffer) X(ResetCommandBuffer) X(QueueSubmit) X(CreateFence) \
    X(DestroyFence) X(WaitForFences) X(ResetFences) X(GetAccelerationStructureBuildSizesKHR) \
    X(CreateAccelerationStructureKHR) X(DestroyAccelerationStructureKHR) X(GetAccelerationStructureDeviceAddressKHR) \
    X(CmdBuildAccelerationStructuresKHR) X(CmdPipelineBarrier) X(CreateDescriptorSetLayout) \
    X(DestroyDescriptorSetLayout) X(CreateDescriptorPool) X(DestroyDescriptorPool) X(AllocateDescriptorSets) \
    X(UpdateDescriptorSets) X(CreateShaderModule) X(DestroyShaderModule) X(CreatePipelineLayout) \
    X(DestroyPipelineLayout) X(CreateComputePipelines) X(DestroyPipeline) X(CmdBindPipeline) \
    X(CmdBindDescriptorSets) X(CmdPushConstants) X(CmdDispatch)

struct Context {
#ifdef _WIN32
    HMODULE loader=nullptr;
#else
    void* loader=nullptr;
#endif
#define DECLARE(n) PFN_vk##n n=nullptr;
    INSTANCE_CALLS(DECLARE)
    DEVICE_CALLS(DECLARE)
#undef DECLARE
    VkInstance instance{};
    VkDevice device{};
    VkPhysicalDevice gpu{};
    VkPhysicalDeviceMemoryProperties memory{};
    VkQueue queue{};
    uint32_t family=0,alignment=0;
    uint64_t primitiveLimit=0,revision=0;
    VkCommandPool pool{};
    VkCommandBuffer cmd{};
    VkFence fence{};
    VkDescriptorSetLayout bindings{};
    VkDescriptorPool descriptors{};
    VkDescriptorSet set{};
    VkPipelineLayout layout{};
    VkPipeline pipeline{};
    VkShaderModule shader{};
    std::string name,backend;
    bool software=false,opaque=false,recording=false;

    struct Buffer {
        VkBuffer handle{};
        VkDeviceMemory allocation{};
        void* mapped=nullptr;
        VkDeviceSize size=0;
        VkDeviceAddress address=0;
    };
    struct Acceleration { VkAccelerationStructureKHR handle{}; Buffer data; };
    struct MeshAccel { Acceleration structure; Buffer vertices,scratch; };
    std::unordered_map<std::uint64_t,MeshAccel> meshes;
    uint64_t geometryId=0;
    void drop(MeshAccel& m){
        if(m.structure.handle)DestroyAccelerationStructureKHR(device,m.structure.handle,nullptr);
        release(m.structure.data);release(m.vertices);release(m.scratch);
    }
    Acceleration blas,tlas;
    Buffer vertices,instances,materials,blasScratch,tlasScratch,output,lamps;
    void release(Buffer& b){
        if(b.mapped)UnmapMemory(device,b.allocation);
        if(b.handle)DestroyBuffer(device,b.handle,nullptr);
        if(b.allocation)FreeMemory(device,b.allocation,nullptr);
        b={};
    }
    void clear(){
        revision=0;
        for(auto& item:meshes)drop(item.second);
        meshes.clear();geometryId=0;
        for(auto a:{&tlas,&blas}){
            if(a->handle)DestroyAccelerationStructureKHR(device,a->handle,nullptr);
            a->handle={};
            release(a->data);
        }
        release(blasScratch);release(tlasScratch);release(instances);release(vertices);release(materials);
    }
    ~Context(){
        if(device){
            if(DeviceWaitIdle)DeviceWaitIdle(device);
            clear();release(output);release(lamps);
            if(pipeline)DestroyPipeline(device,pipeline,nullptr);
            if(shader)DestroyShaderModule(device,shader,nullptr);
            if(layout)DestroyPipelineLayout(device,layout,nullptr);
            if(descriptors)DestroyDescriptorPool(device,descriptors,nullptr);
            if(bindings)DestroyDescriptorSetLayout(device,bindings,nullptr);
            if(fence)DestroyFence(device,fence,nullptr);
            if(pool)DestroyCommandPool(device,pool,nullptr);
            if(DestroyDevice)DestroyDevice(device,nullptr);
        }
        if(instance && DestroyInstance)DestroyInstance(instance,nullptr);
#ifdef _WIN32
        if(loader)FreeLibrary(loader);
#else
        if(loader)dlclose(loader);
#endif
    }

    void open(const std::string& request){
#ifdef _WIN32
        loader=LoadLibraryExW(L"vulkan-1.dll",nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);
        auto get=loader?reinterpret_cast<PFN_vkGetInstanceProcAddr>(GetProcAddress(loader,"vkGetInstanceProcAddr")):nullptr;
#else
        loader=dlopen("libvulkan.so.1",RTLD_NOW|RTLD_LOCAL);
        auto get=loader?reinterpret_cast<PFN_vkGetInstanceProcAddr>(dlsym(loader,"vkGetInstanceProcAddr")):nullptr;
#endif
        auto create=get?reinterpret_cast<PFN_vkCreateInstance>(get(nullptr,"vkCreateInstance")):nullptr;
        if(!create)throw std::runtime_error("TRE Vulkan loader unavailable.");
        VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
        app.pApplicationName="TheRottenEngine";app.apiVersion=VK_API_VERSION_1_2;
        VkInstanceCreateInfo info{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};info.pApplicationInfo=&app;
        check(create(&info,nullptr,&instance),"instance");
#define INIT(n) n=reinterpret_cast<PFN_vk##n>(get(instance,"vk" #n)); if(!n)throw std::runtime_error("Missing vk" #n);
        INSTANCE_CALLS(INIT)
#undef INIT
        const char* extensions[]={VK_KHR_ACCELERATION_STRUCTURE_EXTENSION_NAME,
            VK_KHR_RAY_QUERY_EXTENSION_NAME,VK_KHR_DEFERRED_HOST_OPERATIONS_EXTENSION_NAME};
        uint32_t count=0;
        check(EnumeratePhysicalDevices(instance,&count,nullptr),"adapter count");
        std::vector<VkPhysicalDevice> devices(count);
        check(EnumeratePhysicalDevices(instance,&count,devices.data()),"adapters");
        int preferred=-1;
        VkPhysicalDeviceRayQueryFeaturesKHR ray{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR};
        VkPhysicalDeviceAccelerationStructureFeaturesKHR accel{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR,&ray};
        VkPhysicalDeviceBufferDeviceAddressFeatures addr{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES,&accel};
        for(auto adapter:devices){
            VkPhysicalDeviceAccelerationStructurePropertiesKHR as{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_PROPERTIES_KHR};
            VkPhysicalDeviceProperties2 props{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2,&as};
            GetPhysicalDeviceProperties2(adapter,&props);
            const auto& p=props.properties;
            bool rtx=p.vendorID==0x10de && std::strstr(p.deviceName,"RTX");
            bool cpu=p.deviceType==VK_PHYSICAL_DEVICE_TYPE_CPU;
            if(p.apiVersion<VK_API_VERSION_1_2 || (request=="rtx"&&!rtx) || (request=="auto"&&cpu))continue;
            uint32_t n=0;
            if(EnumerateDeviceExtensionProperties(adapter,nullptr,&n,nullptr)!=VK_SUCCESS)continue;
            std::vector<VkExtensionProperties> ext(n);
            if(EnumerateDeviceExtensionProperties(adapter,nullptr,&n,ext.data())!=VK_SUCCESS)continue;
            bool supported=true;
            for(auto key:extensions)supported&=std::any_of(ext.begin(),ext.end(),[&](const auto& e){return !std::strcmp(key,e.extensionName);});
            if(!supported)continue;
            VkPhysicalDeviceFeatures2 f{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,&addr};
            GetPhysicalDeviceFeatures2(adapter,&f);
            if(!addr.bufferDeviceAddress || !accel.accelerationStructure || !ray.rayQuery)continue;
            GetPhysicalDeviceQueueFamilyProperties(adapter,&n,nullptr);
            std::vector<VkQueueFamilyProperties> queues(n);
            GetPhysicalDeviceQueueFamilyProperties(adapter,&n,queues.data());
            int score=rtx?4:p.deviceType==VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU?3:cpu?0:1;
            for(uint32_t i=0;i<n && score>preferred;++i)if(queues[i].queueFlags&VK_QUEUE_COMPUTE_BIT){
                preferred=score;gpu=adapter;family=i;name=p.deviceName;software=cpu;
                backend=rtx?"rtx":"vulkan";
                alignment=as.minAccelerationStructureScratchOffsetAlignment;
                primitiveLimit=as.maxPrimitiveCount;
            }
        }
        if(!gpu)throw std::runtime_error(request=="rtx"?"TRE requires an NVIDIA RTX device with Vulkan ray queries.":"TRE found no compatible Vulkan ray query device.");
        GetPhysicalDeviceMemoryProperties(gpu,&memory);
        float priority=1;
        VkDeviceQueueCreateInfo queueInfo{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
        queueInfo.queueFamilyIndex=family;queueInfo.queueCount=1;queueInfo.pQueuePriorities=&priority;
        ray={VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR};ray.rayQuery=VK_TRUE;
        accel={VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR,&ray};accel.accelerationStructure=VK_TRUE;
        addr={VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES,&accel};addr.bufferDeviceAddress=VK_TRUE;
        VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,&addr};
        di.queueCreateInfoCount=1;di.pQueueCreateInfos=&queueInfo;
        di.enabledExtensionCount=3;di.ppEnabledExtensionNames=extensions;
        check(CreateDevice(gpu,&di,nullptr,&device),"create device");
#define INIT(n) n=reinterpret_cast<PFN_vk##n>(GetDeviceProcAddr(device,"vk" #n)); if(!n)throw std::runtime_error("Missing vk" #n);
        DEVICE_CALLS(INIT)
#undef INIT
        GetDeviceQueue(device,family,0,&queue);
        VkCommandPoolCreateInfo pi{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
        pi.queueFamilyIndex=family;pi.flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
        check(CreateCommandPool(device,&pi,nullptr,&pool),"command pool");
        VkCommandBufferAllocateInfo ai{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
        ai.commandPool=pool;ai.commandBufferCount=1;ai.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY;
        check(AllocateCommandBuffers(device,&ai,&cmd),"command buffer");
        VkFenceCreateInfo fi{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
        check(CreateFence(device,&fi,nullptr,&fence),"fence");
        setupPipeline();
    }
    void setupPipeline(){
        VkDescriptorSetLayoutBinding entries[4]{};
        for(unsigned i=0;i<4;++i){
            entries[i].binding=i;entries[i].descriptorCount=1;entries[i].stageFlags=VK_SHADER_STAGE_COMPUTE_BIT;
            entries[i].descriptorType=i?VK_DESCRIPTOR_TYPE_STORAGE_BUFFER:VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR;
        }
        VkDescriptorSetLayoutCreateInfo si{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
        si.bindingCount=4;si.pBindings=entries;
        check(CreateDescriptorSetLayout(device,&si,nullptr,&bindings),"descriptor layout");
        VkDescriptorPoolSize sizes[]={{VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR,1},{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,3}};
        VkDescriptorPoolCreateInfo poolInfo{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
        poolInfo.poolSizeCount=2;poolInfo.pPoolSizes=sizes;poolInfo.maxSets=1;
        check(CreateDescriptorPool(device,&poolInfo,nullptr,&descriptors),"descriptor pool");
        VkDescriptorSetAllocateInfo ai{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
        ai.descriptorPool=descriptors;ai.descriptorSetCount=1;ai.pSetLayouts=&bindings;
        check(AllocateDescriptorSets(device,&ai,&set),"descriptors");
        VkPushConstantRange range{VK_SHADER_STAGE_COMPUTE_BIT,0,7*sizeof(Row)};
        VkPipelineLayoutCreateInfo li{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
        li.setLayoutCount=1;li.pSetLayouts=&bindings;li.pushConstantRangeCount=1;li.pPushConstantRanges=&range;
        check(CreatePipelineLayout(device,&li,nullptr,&layout),"pipeline layout");
        VkShaderModuleCreateInfo module{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        module.codeSize=sizeof(treRayCode);module.pCode=reinterpret_cast<const uint32_t*>(treRayCode);
        check(CreateShaderModule(device,&module,nullptr,&shader),"compute shader");
        VkComputePipelineCreateInfo ci{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
        ci.stage.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        ci.stage.stage=VK_SHADER_STAGE_COMPUTE_BIT;ci.stage.module=shader;ci.stage.pName="main";ci.layout=layout;
        check(CreateComputePipelines(device,{},1,&ci,nullptr,&pipeline),"compute pipeline");
    }
    void allocate(Buffer& b,VkDeviceSize bytes,VkBufferUsageFlags usage,bool host=false){
        if(b.handle && b.size>=bytes)return;
        release(b);
        VkBufferCreateInfo info{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        info.size=std::max<VkDeviceSize>(bytes,16);info.usage=usage;
        check(CreateBuffer(device,&info,nullptr,&b.handle),"buffer");
        VkMemoryRequirements req{};
        GetBufferMemoryRequirements(device,b.handle,&req);
        VkMemoryPropertyFlags wanted=host?(VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT):VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT;
        uint32_t i=0;
        for(;i<memory.memoryTypeCount;++i)
            if((req.memoryTypeBits&(1u<<i)) && (memory.memoryTypes[i].propertyFlags&wanted)==wanted)break;
        if(i==memory.memoryTypeCount)throw std::runtime_error("TRE Vulkan required memory type unavailable.");
        VkMemoryAllocateFlagsInfo flags{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_FLAGS_INFO};
        if(usage&VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT)flags.flags=VK_MEMORY_ALLOCATE_DEVICE_ADDRESS_BIT;
        VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,&flags};
        ai.memoryTypeIndex=i;ai.allocationSize=req.size;
        check(AllocateMemory(device,&ai,nullptr,&b.allocation),"allocate");
        check(BindBufferMemory(device,b.handle,b.allocation,0),"bind");
        b.size=info.size;
        if(host)check(MapMemory(device,b.allocation,0,b.size,0,&b.mapped),"map");
        if(flags.flags){
            VkBufferDeviceAddressInfo address{VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO};
            address.buffer=b.handle;b.address=GetBufferDeviceAddress(device,&address);
            if(!b.address)throw std::runtime_error("TRE Vulkan invalid device address.");
        }
    }
    void begin(){
        check(ResetCommandBuffer(cmd,0),"reset command buffer");
        VkCommandBufferBeginInfo bi{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        bi.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        check(BeginCommandBuffer(cmd,&bi),"begin commands");
    }
    void barrier(bool build){
        VkMemoryBarrier barrier{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        auto stage=VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR;
        barrier.srcAccessMask=build?VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR:VK_ACCESS_SHADER_WRITE_BIT;
        barrier.dstAccessMask=build?VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR:VK_ACCESS_HOST_READ_BIT;
        CmdPipelineBarrier(cmd,build?stage:VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                           build?(stage|VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT):VK_PIPELINE_STAGE_HOST_BIT,
                           0,1,&barrier,0,nullptr,0,nullptr);
    }
    void finish(){
        barrier(false);
        check(EndCommandBuffer(cmd),"end commands");
        VkSubmitInfo si{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        si.commandBufferCount=1;si.pCommandBuffers=&cmd;
        check(ResetFences(device,1,&fence),"reset fence");
        check(QueueSubmit(queue,1,&si,fence),"submit");
        check(WaitForFences(device,1,&fence,VK_TRUE,UINT64_MAX),"wait");
    }
    void build(Acceleration& a,const VkAccelerationStructureGeometryKHR& geometry,uint32_t count,bool top,Buffer* localScratch=nullptr){
        VkAccelerationStructureBuildGeometryInfoKHR bi{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR};
        bi.type=top?VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR:VK_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL_KHR;
        bi.flags=VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR;
        bi.mode=VK_BUILD_ACCELERATION_STRUCTURE_MODE_BUILD_KHR;bi.geometryCount=1;bi.pGeometries=&geometry;
        VkAccelerationStructureBuildSizesInfoKHR sizes{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
        GetAccelerationStructureBuildSizesKHR(device,VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR,&bi,&count,&sizes);
        if(!a.handle || a.data.size<sizes.accelerationStructureSize){
            if(a.handle)DestroyAccelerationStructureKHR(device,a.handle,nullptr);
            a.handle={};
            allocate(a.data,sizes.accelerationStructureSize,VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_STORAGE_BIT_KHR|VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT);
            VkAccelerationStructureCreateInfoKHR ci{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_CREATE_INFO_KHR};
            ci.buffer=a.data.handle;ci.size=a.data.size;ci.type=bi.type;
            check(CreateAccelerationStructureKHR(device,&ci,nullptr,&a.handle),"acceleration structure");
        }
        auto& scratch=localScratch?*localScratch:(top?tlasScratch:blasScratch);
        allocate(scratch,sizes.buildScratchSize+alignment,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT|VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT);
        bi.scratchData.deviceAddress=(scratch.address+alignment-1)&~(VkDeviceAddress(alignment)-1);
        bi.dstAccelerationStructure=a.handle;
        VkAccelerationStructureBuildRangeInfoKHR range{count,0,0,0};
        const auto* ranges=&range;
        CmdBuildAccelerationStructuresKHR(cmd,1,&bi,&ranges);
        barrier(true);
    }
    void uploadInstances(Plan& plan,VkBufferUsageFlags input){
        // The previous command buffer completed before this point. Never
        // destroy a BLAS or resize scratch referenced by the current build.
        std::unordered_set<uint64_t> live;
        for(auto& m:plan.instances)if(m.count)live.insert(m.mesh);
        for(auto it=meshes.begin();it!=meshes.end();){
            if(!live.count(it->first)){drop(it->second);it=meshes.erase(it);}
            else ++it;
        }
        allocate(instances,plan.instances.size()*sizeof(VkAccelerationStructureInstanceKHR),input,true);
        begin();recording=true;
        uint32_t n=0;
        for(auto& m:plan.instances){
            if(!m.count)continue;
            auto& item=meshes[m.mesh];
            if(!item.structure.handle){
                allocate(item.vertices,m.count*3*sizeof(Row),input,true);
                for(size_t j=0;j<m.count*3;++j){
                    auto p=m.vertices+5*size_t(m.indices[j]);
                    Row v{p[0],p[1],p[2],0};
                    std::memcpy(static_cast<char*>(item.vertices.mapped)+sizeof(Row)*j,v.data(),sizeof(Row));
                }
                VkAccelerationStructureGeometryKHR g{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR};
                g.geometryType=VK_GEOMETRY_TYPE_TRIANGLES_KHR;
                auto& tris=g.geometry.triangles;
                tris.sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_TRIANGLES_DATA_KHR;
                tris.vertexFormat=VK_FORMAT_R32G32B32_SFLOAT;tris.vertexStride=sizeof(Row);
                tris.vertexData.deviceAddress=item.vertices.address;tris.indexType=VK_INDEX_TYPE_NONE_KHR;
                tris.maxVertex=uint32_t(m.count*3-1);
                build(item.structure,g,uint32_t(m.count),false,&item.scratch);
                ++plan.meshBuilds;
            }
            VkAccelerationStructureDeviceAddressInfoKHR ai{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_DEVICE_ADDRESS_INFO_KHR};
            ai.accelerationStructure=item.structure.handle;
            VkAccelerationStructureInstanceKHR entry{};
            std::memcpy(entry.transform.matrix,m.transform.data(),sizeof(entry.transform.matrix));
            entry.instanceCustomIndex=uint32_t(m.first);
            entry.mask=255;
            entry.accelerationStructureReference=GetAccelerationStructureDeviceAddressKHR(device,&ai);
            if(!entry.accelerationStructureReference)throw std::runtime_error("TRE mesh BLAS address unavailable.");
            std::memcpy(static_cast<char*>(instances.mapped)+n*sizeof(entry),&entry,sizeof(entry));++n;
        }
        VkAccelerationStructureGeometryKHR group{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR};
        group.geometryType=VK_GEOMETRY_TYPE_INSTANCES_KHR;
        group.geometry.instances.sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_INSTANCES_DATA_KHR;
        group.geometry.instances.data.deviceAddress=instances.address;
        build(tlas,group,n,true);
        geometryId=plan.geometry;
        ++plan.builds;
    }
    void upload(const std::vector<rt::Triangle>& scene,uint64_t id,Plan* plan){
        if(id && id==revision)return;
        // Previous dispatch completed at its fence. Keep capacity, record
        // BLAS, TLAS and trace in one submission with separate scratch ranges.
        revision=0;
        opaque=true;
        if(scene.size()>primitiveLimit)throw std::runtime_error("TRE scene exceeds adapter primitive limit.");
        const auto input=VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR|VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT;
        if(!plan)allocate(vertices,scene.size()*3*sizeof(Row),input,true);
        allocate(materials,scene.size()*8*sizeof(Row),VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,true);
        for(size_t i=0;i<scene.size();++i){
            Row face[8];pack(scene[i],face);
            opaque&=scene[i].material.casts && scene[i].material.opacity==1;
            if(!plan)std::memcpy(static_cast<char*>(vertices.mapped)+i*3*sizeof(Row),face,3*sizeof(Row));
            std::memcpy(static_cast<char*>(materials.mapped)+i*sizeof(face),face,sizeof(face));
        }
        if(plan){
            ++plan->materialUploads;
            if(geometryId!=plan->geometry)uploadInstances(*plan,input);
            revision=id;
            return;
        }
        geometryId=0;
        VkAccelerationStructureGeometryKHR g{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR};
        g.geometryType=VK_GEOMETRY_TYPE_TRIANGLES_KHR;
        auto& tris=g.geometry.triangles;
        tris.sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_TRIANGLES_DATA_KHR;
        tris.vertexFormat=VK_FORMAT_R32G32B32_SFLOAT;tris.vertexStride=sizeof(Row);
        tris.vertexData.deviceAddress=vertices.address;tris.indexType=VK_INDEX_TYPE_NONE_KHR;
        tris.maxVertex=scene.empty()?0:uint32_t(scene.size()*3-1);
        begin();recording=true;
        build(blas,g,uint32_t(scene.size()),false);
        VkAccelerationStructureDeviceAddressInfoKHR ai{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_DEVICE_ADDRESS_INFO_KHR};
        ai.accelerationStructure=blas.handle;
        VkAccelerationStructureInstanceKHR instanceData{};
        for(int i=0;i<3;++i)instanceData.transform.matrix[i][i]=1;
        instanceData.mask=255;
        instanceData.accelerationStructureReference=GetAccelerationStructureDeviceAddressKHR(device,&ai);
        if(!instanceData.accelerationStructureReference)throw std::runtime_error("TRE BLAS address unavailable.");
        allocate(instances,sizeof(instanceData),input,true);
        std::memcpy(instances.mapped,&instanceData,sizeof(instanceData));
        VkAccelerationStructureGeometryKHR group{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR};
        group.geometryType=VK_GEOMETRY_TYPE_INSTANCES_KHR;
        group.geometry.instances.sType=VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_INSTANCES_DATA_KHR;
        group.geometry.instances.data.deviceAddress=instances.address;
        build(tlas,group,1,true);
        revision=id;
    }
    const void* render(const rt::Camera& c,const rt::Settings& s,Plan* plan){
        allocate(output,VkDeviceSize(s.width)*s.height*4,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,true);
        VkWriteDescriptorSetAccelerationStructureKHR structure{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET_ACCELERATION_STRUCTURE_KHR};
        structure.accelerationStructureCount=1;structure.pAccelerationStructures=&tlas.handle;
        const LightRows frame(s);
        allocate(lamps,sizeof(frame.rows),VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,true);
        std::memcpy(lamps.mapped,frame.rows.data(),frame.count*sizeof(Row));
        VkDescriptorBufferInfo buffers[]={{materials.handle,0,materials.size},{output.handle,0,output.size},
                                          {lamps.handle,0,lamps.size}};
        VkWriteDescriptorSet writes[4]{};
        for(unsigned i=0;i<4;++i){
            auto& w=writes[i];w.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
            w.dstSet=set;w.dstBinding=i;w.descriptorCount=1;
            w.descriptorType=i?VK_DESCRIPTOR_TYPE_STORAGE_BUFFER:VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR;
            if(i)w.pBufferInfo=&buffers[i-1];else w.pNext=&structure;
        }
        UpdateDescriptorSets(device,4,writes,0,nullptr);
        Row params[]={row(c.origin,c.halfHeight),row(c.right,c.nearDepth),row(c.up,c.farDepth),row(c.forward,opaque?1:0),
                      row(rt::unit(s.light)),row(s.background),{float(s.width),float(s.height),float(s.shadows),float(s.bounces)}};
        if(!recording)begin();
        recording=false;
        CmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,pipeline);
        CmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,layout,0,1,&set,0,nullptr);
        CmdPushConstants(cmd,layout,VK_SHADER_STAGE_COMPUTE_BIT,0,sizeof(params),params);
        CmdDispatch(cmd,(s.width+7)/8,(s.height+7)/8,1);
        auto start=Clock::now();
        finish();
        if(plan)plan->waitMs=elapsed(start);
        return output.mapped;
    }
};
std::unique_ptr<Context> active;
bool skipAuto=false;
}
void reset(){active.reset();skipAuto=false;}
const void* dispatch(const std::vector<rt::Triangle>& triangles,uint64_t revision,const rt::Camera& camera,
                     const rt::Settings& s,const std::string& request,std::string& backend,std::string& device,Plan* plan){
    if(request=="auto" && skipAuto)return nullptr;
    try{
        if(!active || (request=="rtx" && active->backend!="rtx") || (request=="auto" && active->software)){
            auto next=std::make_unique<Context>();
            next->open(request);
            active=std::move(next);
        }
        active->upload(triangles,revision,plan);
        auto pixels=active->render(camera,s,plan);
        backend=active->backend;device=active->name;
        return pixels;
    }catch(const std::runtime_error&){
        active.reset();
        if(request!="auto")throw;
        skipAuto=true;
        return nullptr;
    }
}
} // namespace blue::hardware
