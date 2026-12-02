// Interactive playback in F's verified hybrid-3DGS / NGX Quality renderer.
#include "gaussian_splatting_ui.h"
#include "hardware_support.h"

namespace vk_gaussian_splatting {
void GaussianSplattingUI::advanceDrive()
{
  const auto& instances = m_assets.splatSets.getInstances();
  if(m_drive.keys.empty() || instances.size() != m_drive.layerCount || !m_shaders.valid
     || !prmScene.sceneLoadQueue.empty() || m_plyLoader.getStatus() != PlyLoaderAsync::State::E_READY)
  {
    m_driveClock = {};
    m_drive.cut = true;
    return;
  }
  const auto now = std::chrono::steady_clock::now();
  if(m_driveClock.time_since_epoch().count()) {
    const auto dt = std::chrono::duration<double>(now - m_driveClock).count();
    m_drive.advance(dt);
    if(dt > 0.25) m_drive.cut = true;
  }
  m_driveClock = now;
  size_t exposure{};
  const auto pose = m_drive.sample(&exposure);
  const auto& boxes = m_drive.boxes[exposure];
  const auto& previous = m_drive.boxes[m_drive.cut ? exposure : m_drivePrevExposure];
  prmFrame.replayGuide.x = m_driveCoverage ? 2u : 1u;
  prmFrame.replayGuide.y = uint32_t(std::min<size_t>(boxes.size(), REPLAY_MAX_BOXES));
  for(uint32_t i=0; i<prmFrame.replayGuide.y; ++i) {
    const auto& box=boxes[i];
    auto old=std::find_if(previous.begin(),previous.end(),[&](const auto& b){return b.id==box.id;});
    const bool match=old!=previous.end();
    prmFrame.replayCenter[i]=box.centerYaw;
    prmFrame.replayPrevious[i]=match ? old->centerYaw : box.centerYaw;
    prmFrame.replayHalfId[i]=glm::vec4(box.half,float(match ? box.id : -box.id));
  }
  m_drivePrevExposure=exposure;
  if(m_driveLayer != int(pose.layer)) {
    for(size_t i = 0; i < instances.size(); ++i)
      instances[i]->show = i == 0 || i == pose.layer;
    m_assets.splatSets.setVisibilityDirty();
    m_driveLayer = int(pose.layer);
    // The per-pixel identity/depth check rejects only newly exposed or unmatched surfaces.
    resetFrameCounter();
  }
  Camera camera = m_assets.cameras.getCamera();
  camera.eye = pose.eye;
  camera.ctr = pose.ctr;
  m_assets.cameras.setCamera(camera);
  if(m_drive.cut) {
    m_dlss.resetHistory();
    resetFrameCounter();
    m_drive.cut = false;
  }
}

void GaussianSplattingUI::drawDrive()
{
  const auto* viewport = ImGui::GetMainViewport();
  const auto p = viewport->Pos;
  const auto s = viewport->Size;
  ImGui::SetNextWindowPos(p);
  ImGui::SetNextWindowSize(s);
  ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0, 0));
  ImGui::Begin("Driving replay", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoDocking
               | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings | ImGuiWindowFlags_NoBringToFrontOnFocus);
  if(!m_requestGBufferReinit && m_gBuffers.getSize().width) {
    ImGui::GetWindowDrawList()->AddImage((ImTextureID)getPresentationImageDescriptorSet(), p, ImVec2(p.x+s.x, p.y+s.y));
  }
  ImGui::SetCursorPos(ImVec2(10, 10));
  ImGui::BeginGroup();
  if(ImGui::Button(m_drive.paused ? "Play" : "Pause")) {
    m_drive.paused = !m_drive.paused;
    m_driveClock = {};
  }
  ImGui::SameLine();
  if(ImGui::Button("Restart")) {
    m_drive.time = 0;
    m_drive.cut = true;
    m_driveClock = {};
  }
  ImGui::SameLine();
  bool enabled = m_dlss.isEnabled();
  ImGui::BeginDisabled(!m_dlss.isRuntimeSupported() || !isDlssSupportedPipeline());
  if(ImGui::Checkbox("SR Quality", &enabled)) {
    m_dlss.setEnabled(enabled);
    m_dlss.setSizeMode(DlssDenoiser::SizeMode::eOptimal);
    m_requestUpdateShaders = true;
    m_drive.cut = true;
    resetFrameCounter();
  }
  ImGui::EndDisabled();
  ImGui::SameLine();
  const auto size = m_gBuffers.getSize();
  const char* state = !enabled ? "Native" : (m_dlss.activeSR() ? "SR active" : "SR pending");
  if(m_driveLayer < 0) ImGui::TextUnformatted("Loading scene");
  else ImGui::Text("%s  %ux%u  %.2f / %.2f s", state, size.width, size.height, m_drive.time, m_drive.keys.back().t);
  ImGui::EndGroup();
  ImGui::End();
  ImGui::PopStyleVar();
}
}
