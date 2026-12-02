// Compile against the SPZ sources vendored by the pinned NVIDIA sample.
#include "load-spz.h"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <limits>

int main(int argc, char** argv) {
  if (argc != 2) return 2;
  spz::UnpackOptions options{};
  options.to = spz::CoordinateSystem::RUB;
  auto cloud = spz::loadSpz(argv[1], options);
  size_t count = cloud.numPoints;
  if (!count || cloud.positions.size() != 3 * count || cloud.colors.size() != 3 * count ||
      cloud.rotations.size() != 4 * count || cloud.scales.size() != 3 * count ||
      cloud.alphas.size() != count) return 1;
  for (auto* buffer : {&cloud.positions, &cloud.rotations, &cloud.scales, &cloud.alphas, &cloud.colors})
    for (float v : *buffer) if (!std::isfinite(v)) return 1;
  std::cout << std::setprecision(10) << "points=" << count << " bounds_xyz=";
  for (size_t axis = 0; axis < 3; ++axis) {
    float lo = std::numeric_limits<float>::max(), hi = -lo;
    for (size_t i = axis; i < cloud.positions.size(); i += 3) {
      lo = std::min(lo, cloud.positions[i]);
      hi = std::max(hi, cloud.positions[i]);
    }
    std::cout << "[" << lo << "," << hi << "]";
  }
  std::cout << "\n";
}
