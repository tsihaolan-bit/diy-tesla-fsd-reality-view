// Vulkan integration for an already-initialized NGX context, one device and one queue.
// The renderer owns synchronization, capability parameters and the image views.
#pragma once
#include <cmath>
#include <vulkan/vulkan.h>
#include <nvsdk_ngx_helpers.h>
#include <nvsdk_ngx_helpers_vk.h>

namespace diy {
struct QualityExtent {
    VkExtent2D input{};
    VkExtent2D output{};
};

inline NVSDK_NGX_Result queryQuality(NVSDK_NGX_Parameter* caps, VkExtent2D output, QualityExtent& size) {
    size = {};
    if (!caps || !output.width || !output.height) return NVSDK_NGX_Result_FAIL_InvalidParameter;
    int available = 0;
    auto result = NVSDK_NGX_Parameter_GetI(caps, NVSDK_NGX_Parameter_SuperSampling_Available, &available);
    if (NVSDK_NGX_FAILED(result)) return result;
    if (!available) return NVSDK_NGX_Result_FAIL_FeatureNotSupported;
    VkExtent2D optimal{}, maximum{}, minimum{};
    float sharpness = 0;
    result = NGX_DLSS_GET_OPTIMAL_SETTINGS(caps, output.width, output.height,
        NVSDK_NGX_PerfQuality_Value_MaxQuality, &optimal.width, &optimal.height,
        &maximum.width, &maximum.height, &minimum.width, &minimum.height, &sharpness);
    if (NVSDK_NGX_FAILED(result)) return result;
    if (!optimal.width || !optimal.height) return NVSDK_NGX_Result_FAIL_InvalidParameter;
    size = {optimal, output};
    return result;
}

// Input contract: linear HDR with pre-exposure 1, low-res unjittered pixel MVs,
// Vulkan device depth, one full image per view (no atlas/subrect).
inline NVSDK_NGX_Result createQuality(VkDevice device, VkCommandBuffer cmd, NVSDK_NGX_Parameter* params,
                                      QualityExtent size, bool reverseDepth, NVSDK_NGX_Handle*& handle) {
    if (!device || !cmd || !params || handle || !size.input.width || !size.input.height ||
        !size.output.width || !size.output.height) return NVSDK_NGX_Result_FAIL_InvalidParameter;
    NVSDK_NGX_DLSS_Create_Params create{};
    create.Feature.InWidth = size.input.width;
    create.Feature.InHeight = size.input.height;
    create.Feature.InTargetWidth = size.output.width;
    create.Feature.InTargetHeight = size.output.height;
    create.Feature.InPerfQualityValue = NVSDK_NGX_PerfQuality_Value_MaxQuality;
    create.InFeatureCreateFlags = NVSDK_NGX_DLSS_Feature_Flags_IsHDR | NVSDK_NGX_DLSS_Feature_Flags_MVLowRes |
                                  NVSDK_NGX_DLSS_Feature_Flags_AutoExposure;
    if (reverseDepth) create.InFeatureCreateFlags |= NVSDK_NGX_DLSS_Feature_Flags_DepthInverted;
    return NGX_VULKAN_CREATE_DLSS_EXT1(device, cmd, 1, 1, &handle, params, &create);
}

inline bool hasExtent(const NVSDK_NGX_Resource_VK& resource, VkExtent2D size) {
    if (resource.Type != NVSDK_NGX_RESOURCE_VK_TYPE_VK_IMAGEVIEW) return false;
    const auto& view = resource.Resource.ImageViewInfo;
    return view.Image && view.ImageView && view.Width == size.width && view.Height == size.height;
}

inline NVSDK_NGX_Result evaluateQuality(VkCommandBuffer cmd, NVSDK_NGX_Handle* handle, NVSDK_NGX_Parameter* params,
        QualityExtent size, NVSDK_NGX_Resource_VK& color, NVSDK_NGX_Resource_VK& depth, NVSDK_NGX_Resource_VK& motion,
        NVSDK_NGX_Resource_VK& output, float projectionShiftX, float projectionShiftY, bool reset) {
    if (!cmd || !handle || !params || !std::isfinite(projectionShiftX) || !std::isfinite(projectionShiftY) ||
        !hasExtent(color, size.input) || !hasExtent(depth, size.input) || !hasExtent(motion, size.input) ||
        !hasExtent(output, size.output) || !output.ReadWrite ||
        color.Resource.ImageViewInfo.Image == output.Resource.ImageViewInfo.Image) return NVSDK_NGX_Result_FAIL_InvalidParameter;
    NVSDK_NGX_VK_DLSS_Eval_Params eval{};
    eval.Feature.pInColor = &color;
    eval.Feature.pInOutput = &output;
    eval.pInDepth = &depth;
    eval.pInMotionVectors = &motion;
    eval.InMVScaleX = eval.InMVScaleY = 1.0f;
    // Caller passes projected image displacement in top-left input pixels.
    // The camera sample offset is opposite to the displacement of the projected image.
    eval.InJitterOffsetX = -projectionShiftX;
    eval.InJitterOffsetY = -projectionShiftY;
    eval.InReset = reset;
    eval.InRenderSubrectDimensions = {size.input.width, size.input.height};
    eval.InPreExposure = 1.0f;
    return NGX_VULKAN_EVALUATE_DLSS_EXT(cmd, handle, params, &eval);
}
}  // namespace diy
