// Input keys store the sensor exposure time, follow camera and current layer.
#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>
#include <glm/glm.hpp>
#include <tinygltf/json.hpp>

namespace cfsd {
struct VehicleBox { int id; glm::vec4 centerYaw; glm::vec3 half; };

struct ReplayKey {
  double t;
  glm::vec3 eye, ctr;
  size_t layer;
};

struct DriveReplay {
  std::vector<ReplayKey> keys;
  std::vector<std::vector<VehicleBox>> boxes;
  size_t layerCount{};
  double time{};
  bool paused{}, cut{true};

  void load(const nlohmann::json& data) {
    DriveReplay fresh;
    if(data.contains("diyReplay")) {
      fresh.layerCount = data.at("splats").size();
      auto vec = [](const nlohmann::json& a) {
        glm::vec3 v{a.at(0).get<float>(), a.at(1).get<float>(), a.at(2).get<float>()};
        if(!std::isfinite(v.x) || !std::isfinite(v.y) || !std::isfinite(v.z))
          throw std::runtime_error("non-finite replay pose");
        return v;
      };
      for(const auto& row : data.at("diyReplay")) {
        ReplayKey k{row.at("t"), vec(row.at("eye")), vec(row.at("ctr")), row.at("layer")};
        if(!std::isfinite(k.t) || (fresh.keys.empty() ? k.t != 0 : k.t <= fresh.keys.back().t)
           || k.layer >= fresh.layerCount) throw std::runtime_error("invalid exposure time or instance");
        std::vector<VehicleBox> current;
        if(row.contains("boxes")) {
          for(const auto& b : row.at("boxes")) {
            VehicleBox box{b.at(0), {b.at(1),b.at(2),b.at(3),b.at(4)}, {b.at(5),b.at(6),b.at(7)}};
            if(box.id<=0 || box.id>=16777216 || !glm::all(glm::greaterThan(box.half,glm::vec3(0))))
              throw std::runtime_error("invalid vehicle box");
            current.push_back(box);
          }
        }
        fresh.boxes.push_back(std::move(current));
        fresh.keys.push_back(k);
      }
      if(fresh.keys.empty()) throw std::runtime_error("empty DIY replay");
    }
    *this = std::move(fresh);
  }

  void advance(double dt) {
    if(paused || keys.size() < 2) return;
    time += dt;
    const double end = keys.back().t;
    if(time > end) {
      time = std::fmod(time, end);
      cut = true;
    }
  }

  ReplayKey sample(size_t* exposure=nullptr) const {
    auto next = std::upper_bound(keys.begin(), keys.end(), time,
                                 [](double t, const ReplayKey& k) { return t < k.t; });
    const auto& a = next == keys.begin() ? keys.front() : *std::prev(next);
    const auto& b = next == keys.end() ? a : *next;
    const auto u = a.t == b.t ? 0.0 : (time - a.t) / (b.t - a.t);
    auto eye = glm::mix(a.eye, b.eye, float(u));
    auto ctr = glm::mix(a.ctr, b.ctr, float(u));
    // Ease out to an 18-degree rear quarter and back. Keep camera height and orbit radius.
    const double phase = keys.back().t > 0 ? time / keys.back().t : 0;
    const float angle = float(0.5 * glm::radians(18.0) * (1 - std::cos(6.283185307179586 * phase)));
    const auto d = eye - ctr;
    eye.x = ctr.x + d.x * std::cos(angle) + d.z * std::sin(angle);
    eye.z = ctr.z - d.x * std::sin(angle) + d.z * std::cos(angle);
    const auto& nearest = u < 0.5 ? a : b;
    if(exposure) *exposure = size_t(&nearest - keys.data());
    return {time, eye, ctr, nearest.layer};
  }
};
}
