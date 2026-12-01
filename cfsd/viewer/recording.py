"""Source, camera and coordinate metadata shared by the two replay entries."""

import math

SOURCE_LABELS = {
    "synthetic": ("synthetic", "procedural", "generated"),
    "isaac": ("simulated", "isaac", "unknown"),
    "rosbag": ("unknown", "unknown", "rosbag"),
    "waymo": ("replayed", "waymo", "dataset"),
    "captured": ("captured", "unknown", "unknown"),
    "unspecified": ("unknown", "unknown", "unknown"),
    "replay": ("replayed", "unknown", "unknown"),
}
NATURES = {
    "synthetic": "synthetic", "procedural": "synthetic", "simulated": "simulated",
    "simulation": "simulated", "captured": "captured", "real": "captured",
    "real_capture": "captured", "physical": "captured", "recorded": "replayed",
    "replayed": "replayed", "replay": "replayed", "unknown": "unknown",
    "unspecified": "unknown",
}
IDENTITY = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]


def source_info(value, detail=None):
    if isinstance(value, dict):
        detail = value | (detail or {})
        value = detail.get("legacy_source", detail.get("source", "unspecified"))
    if not isinstance(value, str) or not value:
        raise ValueError("Invalid legacy source")
    detail = detail or {}
    nature, acquisition, container = SOURCE_LABELS.get(value, SOURCE_LABELS["unspecified"])
    declared = detail.get("nature", detail.get("provenance"))
    if declared is not None:
        nature = NATURES.get(declared, "unknown")
        if value == "synthetic" and nature == "captured":
            raise ValueError("Synthetic source cannot be declared a physical capture")
    profile = {
        "legacy_source": value,
        "nature": nature,
        "acquisition": detail.get("acquisition", detail.get("capture_kind", acquisition)),
        "container": detail.get("container", detail.get("recording_container", container)),
    }
    if any(not isinstance(item, str) or not item.strip() for item in profile.values()):
        raise ValueError("Source descriptors must be nonempty strings")
    return profile


def numeric(value):
    return type(value) in (int, float) and math.isfinite(value)


def vector(value):
    if not isinstance(value, list) or len(value) != 3 or not all(map(numeric, value)):
        raise ValueError("Expected finite 3-vector")
    return value


def pose(value):
    if (not isinstance(value, list) or len(value) != 4
            or any(not isinstance(row, list) or len(row) != 4 or not all(map(numeric, row)) for row in value)
            or value[3] != [0, 0, 0, 1]):
        raise ValueError("Expected homogeneous 4×4 transform")
    r = [row[:3] for row in value[:3]]
    for row, a in enumerate(r):
        for column, b in enumerate(r):
            if not math.isclose(sum(x * y for x, y in zip(a, b)), int(row == column), abs_tol=1e-6):
                raise ValueError("Expected an orthonormal rotation")
    det = sum(r[0][i] * (r[1][(i + 1) % 3] * r[2][(i + 2) % 3]
                         - r[1][(i + 2) % 3] * r[2][(i + 1) % 3]) for i in range(3))
    if det < 0:
        raise ValueError("Expected a right-handed transform")
    return value


def transform_point(transform, point):
    return [sum(row[i] * point[i] for i in range(3)) + row[3] for row in transform[:3]]


def source_transform(frame, flu_from_source, flu_origin, d_offset):
    """Convert D-local coordinates to original source-world coordinates."""
    transform = pose(flu_from_source)
    origin = [a + b for a, b in zip(vector(flu_origin), vector(d_offset))]
    reverse = [[transform[column][row] for column in range(3)] + [0] for row in range(3)]
    for row in reverse:
        row[3] = sum(row[i] * (origin[i] - transform[i][3]) for i in range(3))
    reverse.append([0, 0, 0, 1])
    return {
        "source_world_frame": frame,
        "T_source_world_local": reverse,
        "source_origin_m": transform_point(reverse, [0, 0, 0]),
        "d_origin_in_input_m": d_offset,
    }


def camera_heading(calibration):
    rotation = pose(calibration)
    forward, left, up = (rotation[i][2] for i in range(3))
    if math.hypot(forward, left) < .1:
        return "up" if up > 0 else "down"
    if abs(forward) >= abs(left):
        return "forward" if forward > 0 else "rear"
    return "left" if left > 0 else "right"
