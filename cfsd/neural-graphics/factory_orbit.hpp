// Orbit camera for the standalone factory replay, in the renderer's Y-up coordinates.
#pragma once
#include <algorithm>
#include <cmath>
#include <glm/glm.hpp>

struct FactoryOrbit
{
  int view = 0;
  float turn = 0, tilt = 0, zoom = 1;
  glm::vec3 pan{0};
  bool mouseView = false;
  bool freeView = false;
  glm::vec3 lastAnchor{0};
  float lastHeading = 0;

  void select(int index)
  {
    freeView = index==3;
    if(freeView) return;  // Keep the exact current pose when detaching from the rover.
    view = index;
    turn = tilt = 0;
    zoom = 1;
    pan = {};
    mouseView = false;
  }

  void apply(glm::vec3 anchor, float heading, glm::vec3& eye, glm::vec3& target)
  {
    if(freeView) { anchor=lastAnchor; heading=lastHeading; }
    else { lastAnchor=anchor; lastHeading=heading; }
    const glm::vec3 eyes[] = {{-2.20f,1.75f,-.82f}, {-.60f,.90f,2.f}, {-.65f,3.9f,.36f}};
    const glm::vec3 aims[] = {{.85f,.18f,0}, {.34f,.20f,0}, {.1f,0,0}};
    auto offset = eyes[view]-aims[view];
    const float azimuth = std::atan2(offset.z,offset.x) + turn - heading;
    const float elevation = std::clamp(std::asin(offset.y/glm::length(offset))+tilt,-1.42f,1.54f);
    const float c=std::cos(heading), s=std::sin(heading);
    const auto aim=aims[view];
    target = anchor + glm::vec3(c*aim.x+s*aim.z,aim.y,-s*aim.x+c*aim.z) + pan;
    eye = target + glm::length(offset)*zoom*glm::vec3(std::cos(elevation)*std::cos(azimuth),
                             std::sin(elevation),std::cos(elevation)*std::sin(azimuth));
  }
};
