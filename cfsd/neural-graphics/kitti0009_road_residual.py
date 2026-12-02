"""Compare motion-compensated brightness changes in a fixed road crop at common valid pixels."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def residual(folder, i):
    def gray(n):
        image = cv2.imdecode(np.fromfile(folder / f"f{n:03}_main.png", dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise FileNotFoundError(folder / f"f{n:03}_main.png")
        return image[470:665, 60:660]
    a, b = gray(i), gray(i+1)
    def flow(x, y):
        return cv2.calcOpticalFlowFarneback(x, y, None, .5, 3, 21, 4, 7, 1.5, 0)
    y, x = np.indices(a.shape, dtype=np.float32)
    f = flow(a, b)
    u, v = x+f[:,:,0], y+f[:,:,1]
    warped = cv2.remap(b, u, v, cv2.INTER_LINEAR)
    back = cv2.remap(flow(b, a), u, v, cv2.INTER_LINEAR)
    valid = (np.linalg.norm(f+back, axis=2) <= 1) & (a > 8) & (warped > 8)
    crop = np.s_[40:155,40:560]
    return cv2.absdiff(a, warped)[crop], valid[crop]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    samples = [[], []]
    for i in range(16, 44):
        old, a = residual(args.before, i)
        new, b = residual(args.after, i)
        for values, image in zip(samples, (old, new)):
            values.append(image[a & b])
    result = {"crop_xyxy_exclusive": [100,510,620,625], "pairs": 28, "units": "8-bit grayscale"}
    for tag, values in zip(("before","after"), samples):
        x = np.concatenate(values)
        result[tag] = {"common_samples": len(x), "mean": float(x.mean()), "p95": float(np.percentile(x,95))}
    args.out.write_text(json.dumps(result, indent=2), encoding="utf8")
    print(result)
