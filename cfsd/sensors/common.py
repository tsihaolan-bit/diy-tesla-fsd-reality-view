"""File, clock and calibration primitives for the DIY exchange format."""

import json
import math
from pathlib import Path, PureWindowsPath
import re

import numpy as np
from PIL import Image


class ContractError(ValueError):
    """The source or exchanged record cannot be interpreted unambiguously."""


def require(condition, message):
    if not condition:
        raise ContractError(message)


def read_json(path):
    def reject(token):
        raise ContractError(f"Nonfinite JSON value: {token}")

    def finite_float(token):
        value = float(token)
        return value if math.isfinite(value) else reject(token)

    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream, parse_float=finite_float, parse_constant=reject, object_pairs_hook=unique_keys)


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def identifier(value, field):
    require(isinstance(value, str) and value.strip() == value and bool(value), f"{field}: expected an identifier")
    return value


def int_ns(value, field, *, exchange=False):
    if isinstance(value, str) and re.fullmatch(r"0|[1-9][0-9]{0,18}", value):
        value = int(value)
    elif exchange:
        raise ContractError(f"{field}: expected a decimal-string timestamp")
    require(type(value) is int and 0 <= value <= 2**63 - 1, f"{field}: invalid nanoseconds")
    return value


def clock_domain(value):
    value = identifier(value, "clock domain")
    require(re.fullmatch(r"[A-Za-z0-9_.:/-]+", value), f"Invalid clock domain: {value}")
    if value in {"unix", "unix_utc", "unix_epoch_ns"}:
        return "unix_epoch_ns"
    return value


def source_file(root, name):
    require(isinstance(name, str) and bool(name), "Expected a nonempty relative resource path")
    path = Path(name)
    require(not path.is_absolute() and not PureWindowsPath(name).drive and "\\" not in name
            and ".." not in path.parts, f"Resource path leaves its directory: {name}")
    root = root.resolve()
    path = (root / path).resolve()
    require(path.is_relative_to(root) and path.is_file(), f"Resource is missing or outside its directory: {name}")
    return path


def number_matrix(value, size, field):
    try:
        matrix = np.asarray(value, dtype=float)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ContractError(f"{field}: invalid matrix") from exc
    require(matrix.shape == (size, size) and np.isfinite(matrix).all(), f"{field}: invalid matrix")
    return matrix


def pose(value, field):
    matrix = number_matrix(value, 4, field)
    rotation = matrix[:3, :3]
    require(
        np.allclose(matrix[3], [0, 0, 0, 1], atol=1e-7, rtol=0)
        and np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-6, rtol=0)
        and np.isclose(np.linalg.det(rotation), 1, atol=1e-6, rtol=0),
        f"{field}: expected a right-handed rigid transform",
    )
    return matrix


def intrinsics(value, pixel_center):
    K = number_matrix(value, 3, "K")
    require(K[0, 0] > 0 and K[1, 1] > 0 and abs(K[1, 0]) < 1e-8
            and np.allclose(K[2], [0, 0, 1], atol=1e-8, rtol=0), "Invalid pinhole intrinsics")
    require(pixel_center in {"integer", "half_integer"}, "Unknown pixel center")
    if pixel_center == "half_integer":
        K[:2, 2] -= 0.5
    return K


def size_of(record):
    size = (record["image_width"], record["image_height"])
    require(all(type(value) is int and value > 0 for value in size), "Invalid image size")
    return size


def numeric_array(path):
    if path.suffix == ".npy":
        values = np.load(path, allow_pickle=False)
    elif path.suffix.lower() == ".png":
        with Image.open(path) as im:
            require(im.format == "PNG" and im.mode in {"L", "I", "I;16", "I;16B", "I;16L"},
                    "Depth PNG must be single-channel numeric")
            values = np.array(im)
    else:
        raise ContractError("Expected numeric NPY or grayscale PNG")
    require(values.dtype.kind in "iuf", f"{path.name}: expected a real numeric array")
    return values


def depth_metres(path, size, unit, sentinel):
    require(unit in {"m", "mm"}, "Unknown depth unit")
    require(sentinel is None or sentinel == "nan"
            or (type(sentinel) in (int, float) and math.isfinite(sentinel)), "Unknown depth invalid value")
    raw = numeric_array(path).astype(float)
    require(raw.shape == size[::-1], "Registered depth dimensions do not match RGB")
    valid = np.isfinite(raw) & (raw > 0)
    if type(sentinel) in (int, float):
        valid &= raw != sentinel
    depth = np.zeros_like(raw)
    depth[valid] = raw[valid] / (1000 if unit == "mm" else 1)
    return depth


def binary_mask(path, size):
    with Image.open(path) as im:
        require(im.format == "PNG" and im.size == size and im.mode in {"1", "L", "RGB"},
                "Expected an aligned binary PNG mask")
        mask = np.array(im.convert("RGB"))
    require(np.equal(mask, mask[..., :1]).all() and np.isin(mask[..., 0], [0, 255]).all(),
            "PNG mask must contain only grayscale 0 or 255")
    return mask[..., 0] == 255


def transform(points, T):
    return points @ T[:3, :3].T + T[:3, 3]


def backproject_pixel(K, uv, depth):
    """Unproject an integer-centred pixel with optical-axis depth in metres."""
    return (np.linalg.solve(K, np.array([*uv, 1.0]))) * depth
