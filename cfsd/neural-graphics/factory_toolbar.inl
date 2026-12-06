  // Inside drawDrive(), after the frame image. Only the image surface owns the mouse gestures.
  const bool ready=m_driveLayer>=0 && !m_drive.keys.empty();
  if(ready && ImGui::IsKeyPressed(ImGuiKey_F8,false)) {
    const auto stamp=std::chrono::system_clock::now().time_since_epoch();
    m_app->requestScreenShot("factory-view-"+std::to_string(std::chrono::duration_cast<std::chrono::milliseconds>(stamp).count())+".png");
  }
  ImGui::GetWindowDrawList()->AddRectFilled(p, ImVec2(p.x+s.x,p.y+74), IM_COL32(18,23,27,242));
  ImGui::SetCursorPos(ImVec2(10,8));
  ImGui::PushItemFlag(ImGuiItemFlags_NoNav,true); // Handled shortcuts must not also activate the focused widget.
  ImGui::BeginGroup();
  ImGui::BeginDisabled(!ready);
  const char* labels[]={"1 Follow", "2 Side", "3 Top", "4 Free"};
  const ImGuiKey shortcuts[]={ImGuiKey_1, ImGuiKey_2, ImGuiKey_3, ImGuiKey_4};
  for(int i=0;i<4;++i) {
    if(i) ImGui::SameLine();
    if(ImGui::RadioButton(labels[i],(factoryOrbit.freeView?3:factoryOrbit.view)==i) || (ready && ImGui::IsKeyPressed(shortcuts[i],false))) {
      factoryOrbit.select(i);
      m_drive.cut=true;
      LOGI("FACTORY_VIEW %d\n",i+1);
    }
  }
  ImGui::SameLine();
  if(ImGui::Button(m_drive.paused ? "Play [Space]" : "Pause [Space]") || ImGui::IsKeyPressed(ImGuiKey_Space,false)) {
    m_drive.paused=!m_drive.paused;
    m_driveClock={};
    LOGI("FACTORY_PLAY %d t=%.3f\n",int(!m_drive.paused),m_drive.time);
  }
  ImGui::SameLine();
  bool enabled=m_dlss.isEnabled();
  const bool supported=m_dlss.isRuntimeSupported() && isDlssSupportedPipeline();
  ImGui::BeginDisabled(!supported);
  const bool clicked=ImGui::Checkbox("DLSS Quality [D]",&enabled);
  const bool keyed=ready && supported && ImGui::IsKeyPressed(ImGuiKey_D,false);
  if(clicked || keyed) {
    if(keyed && !clicked) enabled=!enabled;
    m_dlss.setEnabled(enabled);
    m_dlss.setSizeMode(DlssDenoiser::SizeMode::eOptimal);
    m_requestUpdateShaders=true;
    m_drive.cut=true;
    resetFrameCounter();
    LOGI("FACTORY_DLSS requested=%d\n",int(enabled));
  }
  ImGui::EndDisabled();
  ImGui::EndDisabled();
  ImGui::SameLine();
  if(!ready) ImGui::TextUnformatted("Loading factory...");
  else ImGui::Text("%s    %.1f s",enabled?(m_dlss.activeSR()?"DLSS active":"DLSS pending"):"Native",m_drive.time);
  ImGui::TextUnformatted("Left drag: orbit    Right drag: pan    Wheel: zoom");
  if(ready) {
    ImGui::SameLine();
    ImGui::SetNextItemWidth(190);
    float seek=float(m_drive.time);
    if(ImGui::SliderFloat("Replay time",&seek,0.f,float(m_drive.keys.back().t),"%.2f s")) {
      m_drive.time=seek;
      m_drive.paused=true;
      m_drive.cut=true;
      m_driveClock={};
    }
  }
  ImGui::EndGroup();
  ImGui::SetCursorPos(ImVec2(0,74));
  ImGui::InvisibleButton("##factory_map",ImVec2(s.x,std::max(1.f,s.y-74)),
                         ImGuiButtonFlags_MouseButtonLeft|ImGuiButtonFlags_MouseButtonRight);
  if(ready && ImGui::IsItemActive()) {
    auto& io=ImGui::GetIO();
    const bool moved=io.MouseDelta.x!=0 || io.MouseDelta.y!=0;
    if(ImGui::IsMouseDragging(ImGuiMouseButton_Left) && moved) {
      factoryOrbit.turn-=io.MouseDelta.x*.006f;
      factoryOrbit.tilt=std::clamp(factoryOrbit.tilt+io.MouseDelta.y*.005f,-2.9f,2.9f);
      factoryOrbit.mouseView=true;
    }
    if(ImGui::IsMouseDragging(ImGuiMouseButton_Right) && moved) {
      const auto cam=m_assets.cameras.getCamera();
      const auto forward=glm::normalize(cam.ctr-cam.eye);
      const auto right=glm::normalize(glm::cross(forward,glm::vec3(0,1,0)));
      const float pix=2.f*glm::length(cam.ctr-cam.eye)*.57735f/std::max(1.f,s.y);
      factoryOrbit.pan+=pix*(-io.MouseDelta.x*right+io.MouseDelta.y*glm::cross(right,forward));
      factoryOrbit.mouseView=true;
    }
  }
  if(ImGui::IsItemDeactivated() && factoryOrbit.mouseView) {
    LOGI("FACTORY_DRAG orbit=%.3f,%.3f pan=%.3f,%.3f,%.3f\n",factoryOrbit.turn,factoryOrbit.tilt,
         factoryOrbit.pan.x,factoryOrbit.pan.y,factoryOrbit.pan.z);
    factoryOrbit.mouseView=false;
  }
  if(ready && ImGui::IsItemHovered() && ImGui::GetIO().MouseWheel!=0) {
    factoryOrbit.zoom=std::clamp(factoryOrbit.zoom*std::exp(-ImGui::GetIO().MouseWheel*.14f),.12f,14.f);
    LOGI("FACTORY_ZOOM %.4f\n",factoryOrbit.zoom);
  }
  ImGui::PopItemFlag();
