// Standard Super Resolution backend for the isolated CFSD build of nvpro's Viewer.
// The upstream raygen shader supplies unjittered pixel motion and Vulkan device depth.
#include <volk.h>
#include "dlss_denoiser.hpp"
#include "sr_quality.hpp"
#include <nvutils/logger.hpp>

namespace {
void syncImages(VkCommandBuffer cmd, VkPipelineStageFlags2 producer, VkPipelineStageFlags2 consumer) {
  VkMemoryBarrier2 barrier{VK_STRUCTURE_TYPE_MEMORY_BARRIER_2};
  barrier.srcStageMask = producer;
  barrier.srcAccessMask = VK_ACCESS_2_MEMORY_WRITE_BIT;
  barrier.dstStageMask = consumer;
  barrier.dstAccessMask = VK_ACCESS_2_MEMORY_READ_BIT | VK_ACCESS_2_MEMORY_WRITE_BIT;
  VkDependencyInfo dependency{VK_STRUCTURE_TYPE_DEPENDENCY_INFO};
  dependency.memoryBarrierCount = 1;
  dependency.pMemoryBarriers = &barrier;
  vkCmdPipelineBarrier2(cmd, &dependency);
}
}

void DlssDenoiser::registerParameters(nvutils::ParameterRegistry* reg) {
  reg->add({"diyDisplay", "Initial DIY display: 0 native, 1 DLSS SR Quality"}, &m_initialMode);
}

void DlssDenoiser::init(const InitResources& r) {
  r.samplerPool->acquireSampler(m_linearSampler);
  m_dlssGBuffers.init({.allocator=r.allocator, .colorFormats=m_bufferInfos,
                       .imageSampler=m_linearSampler, .descriptorPool=r.descriptorPool});
}

bool DlssDenoiser::ensureInitialized(const InitResources& r) {
  if (m_initialized) return false;
  initDenoiser(r);
  return true;
}

void DlssDenoiser::initDenoiser(const InitResources& r) {
  if (m_initialized) return;
  m_device = r.allocator->getDevice();
  m_initialized = true;
  auto result = m_ngx.init({.instance=r.instance, .physicalDevice=r.allocator->getPhysicalDevice(), .device=m_device});
  int supported = 0;
  if (NVSDK_NGX_SUCCEED(result))
    result = NVSDK_NGX_Parameter_GetI(m_ngx.getNgxParams(), NVSDK_NGX_Parameter_SuperSampling_Available, &supported);
  if (NVSDK_NGX_SUCCEED(result) && supported)
    result = NVSDK_NGX_VULKAN_AllocateParameters(&m_featureParams);
  m_dlssSupported = NVSDK_NGX_SUCCEED(result) && supported && m_featureParams;
  setEnabled(m_initialMode == 1);
  if (!m_dlssSupported) LOGW("DIY: native display; SR unavailable (NGX=0x%08x, support=%d)\n", unsigned(result), supported);
}

void DlssDenoiser::deinit(const InitResources& r) {
  if (m_device) vkDeviceWaitIdle(m_device);
  if (m_feature) NVSDK_NGX_VULKAN_ReleaseFeature(m_feature);
  m_feature = nullptr;
  if (m_featureParams) NVSDK_NGX_VULKAN_DestroyParameters(m_featureParams);
  m_featureParams = nullptr;
  m_ngx.deinit();
  m_dlssGBuffers.deinit();
  r.samplerPool->releaseSampler(m_linearSampler);
  m_initialized = false;
}

bool DlssDenoiser::isEnabled() const { return m_settings.enable && m_dlssSupported; }

void DlssDenoiser::setEnabled(bool requested) {
  if (requested == m_settings.enable) return;
  m_settings.enable = requested;
  m_sizeModeChanged = requested;
  resetHistory();
  m_failed = false;
}

void DlssDenoiser::fail(const char* stage, NVSDK_NGX_Result result) {
  LOGE("DIY DLSS SR %s failed (0x%08x); restoring native rendering\n", stage, unsigned(result));
  setEnabled(false);
  m_failed = true;
}

const char* DlssDenoiser::displayStatus() const {
  if (!m_dlssSupported) return "Native | SR unavailable";
  if (m_failed) return "Native | SR failed (see log)";
  if (!isEnabled()) return "Native";
  return m_evaluated ? "DLSS SR Quality | active" : "Native / SR pending";
}

VkExtent2D DlssDenoiser::updateSize(VkCommandBuffer cmd, VkExtent2D size) {
  m_sizeModeChanged = false;
  resetHistory();
  if (!isEnabled() || !size.width || !size.height) return size;
  // The feature owns temporal history and can still be in flight on resize/retry.
  vkDeviceWaitIdle(m_device);
  if (m_feature) {
    auto result = NVSDK_NGX_VULKAN_ReleaseFeature(m_feature);
    if (NVSDK_NGX_FAILED(result)) { fail("release", result); return size; }
    m_feature = nullptr;
  }
  auto result = diy::queryQuality(m_ngx.getNgxParams(), size, m_quality);
  if (NVSDK_NGX_SUCCEED(result))
    result = diy::createQuality(m_device, cmd, m_featureParams, m_quality, false, m_feature);
  if (NVSDK_NGX_FAILED(result)) { fail("create/query", result); return size; }
  if (m_dlssGBuffers.update(cmd, m_quality.input) != VK_SUCCESS) {
    fail("guide allocation", NVSDK_NGX_Result_Fail);
    return size;
  }
  return m_quality.input;
}

VkDescriptorImageInfo DlssDenoiser::getDescriptorImageInfo(shaderio::DlssImages name) const {
  return m_dlssGBuffers.getDescriptorImageInfo(int(name));
}

void DlssDenoiser::setResources() {
  if (!m_feature || !isEnabled()) return;
  using Image = shaderio::DlssImages;
  using Resource = DlssRayReconstruction::ResourceType;
  auto bind = [&](Resource id, Image slot) {
    auto i = uint32_t(slot);
    setResource(id, m_dlssGBuffers.getColorImage(i), m_dlssGBuffers.getColorImageView(i), m_dlssGBuffers.getColorFormat(i));
  };
  bind(Resource::eColorIn, Image::eDlssInputImage);
  bind(Resource::eDepth, Image::eDlssDepth);
  bind(Resource::eMotionVector, Image::eDlssMotion);
}

void DlssDenoiser::setResource(DlssRayReconstruction::ResourceType id, VkImage image, VkImageView view, VkFormat format) {
  if (!m_feature || !isEnabled()) return;
  bool writable = id == DlssRayReconstruction::ResourceType::eColorOut;
  VkExtent2D size = writable ? m_quality.output : m_quality.input;
  m_images[int(id)] = NVSDK_NGX_Create_ImageView_Resource_VK(view, image, {VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1},
                                                             format, size.width, size.height, writable);
}

bool DlssDenoiser::evaluate(VkCommandBuffer cmd, glm::vec2 jitter) {
  using Resource = DlssRayReconstruction::ResourceType;
  auto& color = m_images[int(Resource::eColorIn)];
  auto& output = m_images[int(Resource::eColorOut)];
  syncImages(cmd, VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT);
  auto result = diy::evaluateQuality(cmd, m_feature, m_featureParams, m_quality, color, m_images[int(Resource::eDepth)],
                                    m_images[int(Resource::eMotionVector)], output, jitter.x, jitter.y, m_forceReset);
  if (NVSDK_NGX_FAILED(result)) {
    // Present this frame's ordinary upscale, then rebuild the native pipeline on the next frame.
    syncImages(cmd, VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_2_BLIT_BIT);
    VkImageBlit blit{};
    blit.srcSubresource = blit.dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
    blit.srcOffsets[1] = {int(m_quality.input.width), int(m_quality.input.height), 1};
    blit.dstOffsets[1] = {int(m_quality.output.width), int(m_quality.output.height), 1};
    vkCmdBlitImage(cmd, color.Resource.ImageViewInfo.Image, VK_IMAGE_LAYOUT_GENERAL, output.Resource.ImageViewInfo.Image,
                   VK_IMAGE_LAYOUT_GENERAL, 1, &blit, VK_FILTER_NEAREST);
    fail("evaluate", result);
  } else {
    if (m_forceReset) LOGI("DIY DLSS SR evaluate OK: %ux%u -> %ux%u; history reset\n",
                           m_quality.input.width,m_quality.input.height,m_quality.output.width,m_quality.output.height);
    m_evaluated = true;
    m_forceReset = false;
  }
  syncImages(cmd, VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT);
  return NVSDK_NGX_SUCCEED(result);
}
